import { useCallback, useEffect, useState } from "react";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary, btnSecondary } from "../styles/classes.js";

export default function TasksPage() {
  usePageTitle("Tasks");
  const { api } = useServices();
  const [tasks, setTasks] = useState([]);
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const [priority, setPriority] = useState(3);
  const [error, setError] = useState("");
  const refresh = useCallback(() => api.listTasks().then(setTasks).catch((e) => setError(e.message)), [api]);
  useEffect(() => { refresh(); }, [refresh]);
  async function add(event) {
    event.preventDefault();
    try {
      await api.createTask({ title, due_at: due ? new Date(due).toISOString() : null, priority });
      setTitle(""); setDue(""); await refresh();
    } catch (e) { setError(e.message); }
  }
  async function complete(task) {
    try { await api.updateTask(task.id, true); await refresh(); } catch (e) { setError(e.message); }
  }
  return <section className="mx-auto max-w-3xl space-y-5 p-4" aria-labelledby="tasks-title">
    <header><h1 id="tasks-title" className="text-xl font-semibold">Tasks and reminders</h1><p className="mt-1 text-sm text-hud-muted">Reminders are stored locally and resume after JARVIS restarts.</p></header>
    <form onSubmit={add} className="grid gap-2 sm:grid-cols-[1fr_auto_auto_auto]"><label className="sr-only" htmlFor="task-title">Task</label><input id="task-title" className="rounded border border-hud-border bg-hud-panel px-3 py-2" placeholder="Task" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} required /><label className="sr-only" htmlFor="task-due">Reminder time</label><input id="task-due" type="datetime-local" className="rounded border border-hud-border bg-hud-panel px-2" value={due} onChange={(e) => setDue(e.target.value)} /><label className="sr-only" htmlFor="task-priority">Priority</label><select id="task-priority" className="rounded border border-hud-border bg-hud-panel px-2" value={priority} onChange={(e) => setPriority(Number(e.target.value))}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>Priority {n}</option>)}</select><button className={btnPrimary}>Add task</button></form>
    {error && <p role="alert">{error}</p>}
    {tasks.length === 0 ? <p className="rounded border border-hud-secondary p-4 text-hud-muted">No open tasks.</p> : <ul className="divide-y divide-hud-secondary rounded border border-hud-secondary">{tasks.map((task) => <li key={task.id} className="flex items-center gap-3 p-3"><input type="checkbox" aria-label={`Complete ${task.title}`} checked={task.completed} onChange={() => complete(task)} /><div className="min-w-0 flex-1"><p className="break-words">{task.title}</p><p className="text-xs text-hud-muted">Priority {task.priority}{task.due_at ? ` · Reminder ${new Date(task.due_at).toLocaleString()}` : ""}</p></div><button className={btnSecondary} onClick={() => complete(task)}>Done</button></li>)}</ul>}
  </section>;
}
