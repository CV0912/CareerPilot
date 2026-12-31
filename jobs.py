"""Extract only allowlisted profile fields. Raw documents never leave this module."""

import json
import os
import re
from io import BytesIO
from zipfile import ZipFile
from urllib.parse import urlsplit

from docx import Document
from pypdf import PdfReader
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

SKILLS = "Python|Java|JavaScript|TypeScript|React|Node.js|SQL|PostgreSQL|MongoDB|C++|C#|Go|Rust|HTML|CSS|Tailwind|FastAPI|Django|Flask|Spring|Git|Linux|AWS|Azure|GCP|Docker|Kubernetes|Machine Learning|Deep Learning|TensorFlow|PyTorch|NLP|RAG|LLM|LangChain|MCP|Pandas|Excel|Power BI|Tableau|Figma|Robotics|ROS|Selenium|Automation".split(
    "|"
)
DEGREES = (
    "B.Tech|BTech|M.Tech|MTech|B.E.|BSc|MSc|MBA|MCA|BCA|PhD|Bachelor|Master".split("|")
)


def detect(text, vocabulary):
    return [
        s
        for s in vocabulary
        if re.search(r"(?<!\w)" + re.escape(s) + r"(?!\w)", text, re.I)
    ]


def years(text):
    interval = re.search(r"\b(\d{1,2})\s*[-–]\s*\d+\s*(?:years?|yrs?)\b", text, re.I)
    if interval:
        return int(interval[1])
    if re.search(r"\bfresher\b", text, re.I):
        return 0
    match = re.search(r"\b(\d{1,2})\+?\s*(?:years?|yrs?)\b", text, re.I)
    return int(match[1]) if match else None


def parse_resume(data, filename):
    stream = BytesIO(data)
    if filename.lower().endswith(".pdf"):
        reader = PdfReader(stream)
        if len(reader.pages) > 20:
            raise ValueError
        text = "\n".join(page.extract_text() for page in reader.pages)
    elif filename.lower().endswith(".docx"):
        with ZipFile(stream) as archive:
            if sum(i.file_size for i in archive.infolist()) > 25_000_000:
                raise ValueError
        doc = Document(stream)
        lines = [p.text for p in doc.paragraphs]
        lines.extend(
            c.text for table in doc.tables for row in table.rows for c in row.cells
        )
        text = "\n".join(lines)
    else:
        raise ValueError
    if not text.strip():
        raise ValueError
    return dict(
        skills=detect(text, SKILLS), education=detect(text, DEGREES), years=years(text)
    )


def parse_listings(text):
    """Read the numbered Markdown cards returned by Alumnx's two search tools."""
    rows = []
    for block in re.split(r"(?m)^[ \t]*\d+\.\s+\*\*", text)[1:]:
        title, _, body = block.partition("**")
        company, _, details = body.partition("\n")
        link = re.search(r"Apply:\s*(https://\S+)", details)
        if not link:
            continue
        fields = dict(re.findall(r"(Experience|Location|Skills):\s*([^|\r\n]+)", details))
        rows.append(dict(title=title.strip(), company=company.strip().removeprefix("at "),
                         location=fields.get("Location", "").strip(),
                         experience=fields.get("Experience", "").strip(),
                         skills=fields.get("Skills", "").strip(), url=link[1]))
    if not rows and not re.search(r"\bno (?:matching )?jobs\b", text, re.I):
        raise ValueError("Unrecognized listing format")
    return rows


async def search_jobs_by_keyword(query):
    # The portal matches literal phrases. Strip conversational wrappers.
    keyword = re.sub(r"\b(find|show|me|jobs?|vacancies|openings|for|in)\b", " ", query, flags=re.I)
    return await _search("search_jobs_by_keyword", " ".join(keyword.split()) or query.strip())


async def _search(name, query):
    """Call exactly the configured search operation, never a model-selected tool."""
    url = os.environ["MCP_URL"]

    if name not in {"search_jobs_by_resume", "search_jobs_by_keyword"}:
        raise ValueError
    async with streamable_http_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            schema = next(
                tool.inputSchema
                for tool in (await session.list_tools()).tools
                if tool.name == name
            )
            fields = schema.get("required") or list(schema["properties"])
            field = next(
                (
                    key
                    for key in fields
                    if key.lower()
                    in {
                        "query",
                        "keyword",
                        "keywords",
                        "resume",
                        "resume_text",
                        "resumetext",
                    }
                ),
                fields[0],
            )
            result = await session.call_tool(name, {field: query})
            if result.isError:
                raise ValueError
            raw = "\n".join(part.text for part in result.content if hasattr(part, "text"))
            try:
                payload = result.structuredContent or json.loads(raw)
            except json.JSONDecodeError:
                return parse_listings(raw)
            for key in ("result", "data", "jobs", "results"):
                if isinstance(payload, dict) and key in payload:
                    payload = payload[key]
            if not isinstance(payload, list):
                raise ValueError
            return payload


async def search_jobs_by_resume(profile, preference):
    fields = profile["skills"] + profile["education"]
    if profile["years"] is not None:
        fields.append(f"{profile['years']} years")
    return await _search("search_jobs_by_resume", " ".join(fields + [preference]))


def rank(rows, profile, location):
    """Weight skill coverage most heavily. Missing experience stays unknown."""
    unique = {}
    for row in rows:
        link = (
            row.get("apply_url")
            or row.get("url")
            or row.get("link")
            or row.get("applyUrl")
        )
        title = row.get("title") or row.get("job_title") or row.get("jobTitle")
        if (
            not title
            or not link
            or urlsplit(link).scheme != "https"
            or not urlsplit(link).hostname
        ):
            continue
        company = str(row.get("company") or row.get("companyName") or "")
        city = str(row.get("location", ""))
        description = f"{title} {row.get('description', '')} {row.get('skills', '')}"
        required = set(detect(description, SKILLS))
        known = set(profile.get("skills", []))
        minimum = years(str(row.get("experience", "")) + " " + description)
        experience = profile.get("years")
        score = 70 * len(required & known) / max(len(required), 1)
        if minimum is not None and experience is not None and experience >= minimum:
            score += 20
        if location and location.lower() in city.lower():
            score += 10
        unique[link.split("#")[0]] = dict(
            title=title,
            company=company,
            city=city,
            link=link,
            matches=sorted(required & known),
            gaps=sorted(required - known) if profile else [],
            minimum=minimum,
            score=round(score),
        )
    if rows and not unique:
        raise ValueError
    return sorted(unique.values(), key=lambda job: -job["score"])[:6]
