import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Send,
  Plus,
  MessageCircle,
  ChartNoAxesColumn,
  Paperclip,
  BookOpen,
  BriefcaseBusiness,
  FileText,
  ArrowUpRight,
  MapPin,
  Menu,
  Smile,
  Meh,
  Frown,
  X,
} from "lucide-react";
import { BarChart, Bar, XAxis, Tooltip, ResponsiveContainer } from "recharts";
import "./style.css";

const ratings = ["Happy", "Neutral", "Not happy"];
const icons = [Smile, Meh, Frown];

async function request(path, data) {
  const response = await fetch(
    "/api/" + path,
    data ? { method: "POST", body: data } : {},
  );
  if (!response.ok)
    throw Error(
      (await response.json().catch(() => ({}))).detail ||
        "Request failed. Please retry.",
    );
  return response.json();
}

function Logo() {
  return (
    <span className="logo">
      <Send size={21} />
    </span>
  );
}

function Reply({ turn, rate }) {
  const { profile, answer, jobs, sources, rating } = turn;
  return (
    <article>
      <div className="mine">{turn.question}</div>
      <div className="flex gap-3">
        <Logo />
        <div className="bubble">
          {profile.skills && (
            <details open>
              <summary>Résumé profile</summary>
              <p>
                {[...profile.skills, ...profile.education].join(" · ") ||
                  "No known skills detected"}{" "}
                · {profile.years ?? "Unknown"} years
              </p>
            </details>
          )}
          <div className="whitespace-pre-line">{answer}</div>
          {sources.map(([title, text], i) => (
            <details key={i}>
              <summary>{title}</summary>
              {text}
            </details>
          ))}
          {jobs.map((job) => (
            <section key={job.link}>
              <a href={job.link} target="_blank" rel="noopener noreferrer">
                {job.title} ↗
              </a>
              <p>
                {job.company} · {job.city}{" "}
                {job.minimum != null && " · " + job.minimum + "+ years"}
              </p>
              {job.matches.length > 0 && (
                <p>Matched · {job.matches.join(", ")}</p>
              )}
              {job.gaps.length > 0 && (
                <p>Missing from profile · {job.gaps.join(", ")}</p>
              )}
            </section>
          ))}
          {turn.offline && <small>Local mode · Gemini unavailable</small>}
          <div className="flex gap-2 mt-3">
            {icons.map((Icon, i) => (
              <button
                key={i}
                title={ratings[i]}
                aria-label={ratings[i]}
                className={rating === ratings[i] ? "selected" : ""}
                onClick={() => rate(turn.id, ratings[i])}
              >
                <Icon size={18} />
              </button>
            ))}
          </div>
        </div>
      </div>
    </article>
  );
}

function totals(turns) {
  const stages = turns.flatMap((t) => t.usage);
  const sum = (field) => stages.reduce((n, s) => n + s[field], 0);
  return (
    sum("incoming") +
    " in · " +
    sum("outgoing") +
    " out · " +
    (stages.some((s) => s.cost == null)
      ? "Rates unset"
      : "Est. $" + sum("cost").toFixed(7))
  );
}

function Analytics({ turns, chats }) {
  const topics = [...new Set(turns.map((t) => t.topic))].map((topic) => ({
    topic,
    count: turns.filter((t) => t.topic === topic).length,
  }));
  return (
    <div className="analytics">
      <h1>Conversation insights</h1>
      <p>
        {chats.length} chats · {turns.length} questions · {totals(turns)}
      </p>
      <section>
        <b>Questions by topic</b>
        {topics.length ? (
          <ResponsiveContainer width="100%" height={175}>
            <BarChart data={topics}>
              <XAxis dataKey="topic" />
              <Tooltip />
              <Bar
                dataKey="count"
                fill="#168374"
                radius={[6, 6, 0, 0]}
                maxBarSize={48}
              />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <p>Ask a question to start tracking topics.</p>
        )}
      </section>
      <div className="grid sm:grid-cols-2 gap-3">
        {["Human feedback", "AI sentiment"].map((label, i) => (
          <section key={label}>
            <b>{label}</b>
            {ratings.map((r) => (
              <p key={r}>
                {r}
                <strong className="float-right">
                  {
                    turns.filter(
                      (t) => (i ? !t.rating && t.sentiment : t.rating) === r,
                    ).length
                  }
                </strong>
              </p>
            ))}
          </section>
        ))}
      </div>
      <h2>Usage by conversation</h2>
      {chats.map((first) => {
        const group = turns.filter((t) => t.chat === first.chat);
        return (
          <details key={first.chat}>
            <summary>
              {first.question} · {totals(group)}
            </summary>
            {group.map((t) => (
              <section key={t.id}>
                <b>{t.question}</b>
                <p>{totals([t])}</p>
                <p>
                  {t.rating
                    ? "Human · " + t.rating
                    : t.sentiment
                      ? "AI · " + t.sentiment
                      : "Unrated"}
                </p>
                {t.usage.map((s) => (
                  <p key={s.stage}>
                    {s.stage} · {totals([{ usage: [s] }])} · {s.thinking}{" "}
                    thinking
                  </p>
                ))}
              </section>
            ))}
          </details>
        );
      })}
    </div>
  );
}

function App() {
  const [turns, setTurns] = useState([]);
  const [chat, setChat] = useState(() => crypto.randomUUID());
  const [stats, setStats] = useState(false);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [city, setCity] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const upload = useRef(),
    end = useRef(),
    input = useRef();
  const refresh = async () => setTurns(await request("history"));
  useEffect(() => {
    refresh().catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView();
  }, [turns, chat, busy, stats]);
  const thread = turns.filter((t) => t.chat === chat);
  const chats = turns
    .filter((t, i) => turns.findIndex((row) => row.chat === t.chat) === i)
    .reverse();

  function select(id) {
    setChat(id);
    setStats(false);
    setOpen(false);
    setFile(null);
    setText("");
    setError("");
  }
  async function rate(id, rating) {
    const data = new FormData();
    data.set("rating", rating);
    try {
      await request("rate/" + id, data);
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }
  async function send(question) {
    if (busy || (!question.trim() && !file)) return;
    setBusy(true);
    setError("");
    const data = new FormData();
    data.set("chat", chat);
    data.set("question", question.trim() || "Match my résumé");
    data.set("location", city);
    if (file) data.set("resume", file);
    try {
      await request("chat", data);
      await refresh();
      setFile(null);
      setText("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const starters = [
    [
      BookOpen,
      "Explore programs",
      "What programs does Alumnx offer?",
      () => send("What programs does Alumnx offer?"),
    ],
    [
      FileText,
      "Match my résumé",
      "Upload a PDF or Word document",
      () => upload.current.click(),
    ],
    [
      BriefcaseBusiness,
      "Find open roles",
      "Search jobs by role or skill",
      () => {
        setText("Find jobs for ");
        input.current.focus();
      },
    ],
  ];
  return (
    <main>
      <aside className={open ? "show" : ""}>
        <div className="brand">
          <Logo />
          CareerPilot
          <button className="mobile ml-auto" onClick={() => setOpen(false)}>
            <X />
          </button>
        </div>
        <button className="new" onClick={() => select(crypto.randomUUID())}>
          <Plus size={19} /> New chat
        </button>
        <small>RECENT CHATS</small>
        <nav>
          {chats.length === 0 && <p>Your conversations will appear here.</p>}
          {chats.map((t) => (
            <button
              key={t.id}
              className={!stats && chat === t.chat ? "active" : ""}
              onClick={() => select(t.chat)}
            >
              <MessageCircle size={16} />
              <span className="truncate">{t.question}</span>
            </button>
          ))}
        </nav>
        <button
          className={stats ? "active" : ""}
          onClick={() => {
            setStats(true);
            setOpen(false);
          }}
        >
          <ChartNoAxesColumn /> Analytics
        </button>
        <div className="user">
          <strong>CP</strong>Student workspace
        </div>
      </aside>
      <div className="workspace">
        <header>
          <button className="mobile" onClick={() => setOpen(true)}>
            <Menu />
          </button>
          {stats ? "Analytics" : "Career assistant"}
          <span className="ml-auto">Alumnx AI Labs</span>
        </header>
        <div className="scroll">
          {stats ? (
            <Analytics turns={turns} chats={chats} />
          ) : (
            <div className="thread">
              {!thread.length && !busy && (
                <div className="welcome">
                  <svg
                    width="180"
                    height="108"
                    viewBox="0 0 180 108"
                    aria-hidden="true"
                  >
                    <circle cx="94" cy="55" r="49" fill="#d2f3e7" />
                    <path
                      d="M4 82Q54 106 58 75T34 71Q29 91 87 60"
                      stroke="#208372"
                      strokeDasharray="4 4"
                      fill="none"
                    />
                    <path
                      d="M62 43L140 15L111 89L94 64L80 77L81 55Z"
                      fill="#12685e"
                    />
                    <path d="M62 43L140 15L81 55Z" fill="#42c9a6" />
                    <path d="M81 55L140 15L92 62L80 77Z" fill="#94e7ca" />
                    <path
                      d="M46 21v16m-8-8h16M147 68v18m-9-9h18"
                      stroke="#eaa546"
                      strokeWidth="3"
                    />
                  </svg>
                  <h1>Where to next?</h1>
                  <p>
                    Explore Alumnx programs, review your résumé, or find your
                    next role.
                  </p>
                  <div className="cards">
                    {starters.map(([Icon, title, subtitle, action]) => (
                      <button key={title} onClick={action}>
                        <i>
                          <Icon size={21} />
                        </i>
                        <ArrowUpRight size={17} />
                        <b>{title}</b>
                        <span>{subtitle}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {thread.map((t) => (
                <Reply key={t.id} turn={t} rate={rate} />
              ))}
              {busy && (
                <p className="animate-pulse">Working on your request…</p>
              )}
              <div ref={end} />
            </div>
          )}
        </div>
        {!stats && (
          <footer>
            {error && <p role="alert">{error}</p>}
            {file && (
              <button onClick={() => setFile(null)}>
                {file.name} <X size={15} />
              </button>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                send(text);
              }}
            >
              <input
                type="file"
                hidden
                ref={upload}
                accept=".pdf,.docx"
                onChange={(e) => {
                  setFile(e.target.files[0]);
                  e.target.value = "";
                }}
              />
              <button
                type="button"
                title="Attach résumé"
                onClick={() => upload.current.click()}
              >
                <Paperclip size={21} />
              </button>
              <input
                ref={input}
                disabled={busy}
                value={text}
                maxLength={1500}
                placeholder="Ask CareerPilot anything…"
                onChange={(e) => setText(e.target.value)}
              />
              <button className="send" disabled={busy} aria-label="Send">
                <Send size={19} />
              </button>
            </form>
            <label>
              <MapPin size={14} />
              <input
                value={city}
                placeholder="Preferred job location"
                onChange={(e) => setCity(e.target.value)}
              />
            </label>
          </footer>
        )}
      </div>
    </main>
  );
}
createRoot(document.getElementById("root")).render(<App />);
