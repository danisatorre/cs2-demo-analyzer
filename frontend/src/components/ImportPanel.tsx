import type { Job } from "../api";
import type { Imports } from "../hooks";
import { Notice } from "./Notice";

const STATUS: Record<Job["status"], string> = {
  queued: "En cola",
  running: "Analizando",
  done: "Importada",
  duplicate: "Ya estaba importada",
  failed: "No se pudo importar",
  cancelled: "Cancelada",
};

export function ImportPanel({ imports }: { imports: Imports }) {
  const { jobs, problems } = imports;
  if (jobs.length === 0 && problems.length === 0) return null;
  const pending = jobs.filter((j) => j.status === "queued" || j.status === "running").length;
  return (
    <section className="imports" aria-label="Importaciones">
      <div className="section-head">
        <h2>{pending > 0 ? `Importando, ${pending === 1 ? "queda 1" : `quedan ${pending}`}` : "Importaciones"}</h2>
        {jobs.length > pending && (
          <button className="quiet" onClick={() => void imports.clear()}>
            Limpiar terminadas
          </button>
        )}
      </div>
      {problems.map((problem) => (
        <Notice key={problem} tone="bad">
          {problem}
        </Notice>
      ))}
      <ul className="jobs">
        {jobs.map((job) => (
          <JobRow key={job.id} job={job} onCancel={() => void imports.cancel(job.id)} />
        ))}
      </ul>
    </section>
  );
}

function JobRow({ job, onCancel }: { job: Job; onCancel: () => void }) {
  const active = job.status === "queued" || job.status === "running";
  return (
    <li>
      <span className="file" title={job.path}>
        {job.file_name}
      </span>
      <span className={job.status === "failed" ? "bad-mark" : "muted"}>
        {job.status === "running" ? (job.stage ?? "Preparando") : STATUS[job.status]}
      </span>
      {active ? (
        <button className="quiet" onClick={onCancel}>
          Cancelar
        </button>
      ) : job.match_id ? (
        <a href={`#/partidas/${job.match_id}`}>Ver partida</a>
      ) : (
        <span />
      )}
      {job.status === "running" && (
        <progress value={job.progress} max={1} aria-label={`Progreso de ${job.file_name}`} />
      )}
      {job.error && <p className="job-error">{job.error}</p>}
    </li>
  );
}
