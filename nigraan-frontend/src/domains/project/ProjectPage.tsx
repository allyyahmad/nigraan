import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";

/**
 * The project page (F8; 6.0i): what Nigraan is, for anyone who is not signing
 * in: examiners, visitors, a society's committee. Outside the console's sign-in
 * flow and built from the same design system: graphite, one ink, hue only where
 * it means something, and no claims the project cannot show. Every figure here
 * was measured by the browser journeys on 22 October 2026; what is not built or
 * not measured yet is said to be so.
 */

const LOOP = [
  {
    step: "Watch",
    text: "The estate's cameras feed one server on its own network. A cascade of cheap checks (a frame budget, motion, a person, chaotic movement) passes only what might matter to the models: 1.3% of a day's frames reached the classifier.",
    shot: "/project/console.png",
    alt: "The operator console: the camera wall and the alert queue",
  },
  {
    step: "Decide",
    text: "A detection is an alert on the operator's screen in under a second, ordered by priority. Verifying and dismissing cost the same two keys, so the easy path is not the one that sends a guard.",
    shot: null,
    alt: "",
  },
  {
    step: "Dispatch",
    text: "Security command sees every camera and guard on the estate's own map tiles, and the nearest guard on duty is already chosen. The assignment reached the guard's phone in 0.35 to 2.5 seconds.",
    shot: "/project/command.png",
    alt: "The command console: the estate map with incident pins and a guard",
  },
  {
    step: "Respond",
    text: "The guard app, in English or Urdu, buzzes with what and where. Accept, on scene, resolve with what was found; with no network, each step is kept and sent when the connection returns.",
    shot: "/project/guard.png",
    alt: "The guard app showing a new assignment",
  },
  {
    step: "Review",
    text: "Every incident has its record: evidence with faces blurred, the response timed step by step, a report on A4. Managers see where and when incidents happen, and what operators dismissed or reported missed goes back into training.",
    shot: null,
    alt: "",
  },
] as const;

const TEAM = [
  ["Muhammad Hashir", "CIIT/SP23-BDS-034/ISB"],
  ["Sarwat Irum Irfani", "CIIT/SP23-BDS-046/ISB"],
  ["Ali Ahmad", "CIIT/SP23-BDS-006/ISB"],
] as const;

export default function ProjectPage() {
  return (
    <div className="min-h-screen overflow-y-auto bg-canvas font-ui text-ink">
      <header className="mx-auto flex w-full max-w-[1120px] items-center justify-between px-6 py-5">
        <span className="font-data text-label font-semibold tracking-[0.18em]">NIGRAAN</span>
        <Link
          to="/login"
          className="inline-flex items-center gap-1.5 rounded-soft px-3 py-1.5 text-label ring-1 ring-inset ring-line-strong hover:bg-line/40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        >
          Sign in to the console <ArrowRight aria-hidden className="size-4" />
        </Link>
      </header>

      <main className="mx-auto w-full max-w-[1120px] px-6 pb-20">
        <section className="max-w-3xl pt-12">
          <h1 className="text-[40px] font-semibold leading-[1.1] tracking-tight">
            Edge-AI surveillance and dispatch for gated estates.
          </h1>
          <p className="mt-5 text-[18px] leading-relaxed text-ink-muted">
            A society already has cameras and a few guards at night, and nobody can watch every screen.
            Nigraan watches them on one server inside the estate, raises what matters to an operator, and
            sends the nearest guard, with the internet up or down.
          </p>
        </section>

        <section aria-labelledby="loop" className="mt-20">
          <h2 id="loop" className="text-label font-semibold uppercase tracking-[0.12em] text-ink-muted">
            From a camera to a guard on the scene
          </h2>
          <ol className="mt-6 divide-y divide-line border-y border-line">
            {LOOP.map((item, n) => (
              <li key={item.step} className="grid gap-6 py-8 md:grid-cols-[3rem_1fr_minmax(0,26rem)]">
                <span className="font-data text-label text-ink-muted">{String(n + 1).padStart(2, "0")}</span>
                <div>
                  <h3 className="text-title">{item.step}</h3>
                  <p className="mt-2 max-w-prose text-body leading-relaxed text-ink-muted">{item.text}</p>
                </div>
                {item.shot ? (
                  <img
                    src={item.shot}
                    alt={item.alt}
                    loading="lazy"
                    className={
                      item.shot.includes("guard")
                        ? "mx-auto w-full max-w-[15rem] rounded-soft ring-1 ring-line"
                        : "w-full rounded-soft ring-1 ring-line"
                    }
                  />
                ) : (
                  <span aria-hidden />
                )}
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="link" className="mt-20 grid gap-10 md:grid-cols-2">
          <div>
            <h2 id="link" className="text-title">
              When the internet goes
            </h2>
            <p className="mt-3 text-body leading-relaxed text-ink-muted">
              The cameras, the server and the guards&apos; phones share the estate&apos;s own network, so the
              internet is never in the path of an alert. With the uplink cut while an incident was open, the
              dispatch still reached the guard in 2.5 seconds; only messages that leave the estate wait for
              the link.
            </p>
          </div>
          <div>
            <h2 className="text-title">Where it stands</h2>
            <p className="mt-3 text-body leading-relaxed text-ink-muted">
              Built and working end to end: the detection pipeline and its cascade, triage, the operator and
              command consoles, the guard app, investigation and the assistant. Still to come: the trained
              crime models and their evaluation, and following a person across cameras, which needs a
              re-identification model. Until then the system says so on its screens rather than show a number
              it has not earned.
            </p>
          </div>
        </section>

        <section aria-labelledby="project" className="mt-20 border-t border-line pt-10">
          <h2 id="project" className="text-label font-semibold uppercase tracking-[0.12em] text-ink-muted">
            The project
          </h2>
          <dl className="mt-6 grid gap-x-10 gap-y-4 text-body sm:grid-cols-[12rem_1fr]">
            <dt className="text-ink-muted">Final-year project</dt>
            <dd>BS Data Science (2023 to 2027), COMSATS University Islamabad, Islamabad Campus</dd>
            <dt className="text-ink-muted">Supervisor</dt>
            <dd>Mam Nusrat Shaheen</dd>
            <dt className="text-ink-muted">Team</dt>
            <dd>
              <ul className="space-y-1">
                {TEAM.map(([name, reg]) => (
                  <li key={reg}>
                    {name} <span className="font-data text-label text-ink-muted">{reg}</span>
                  </li>
                ))}
              </ul>
            </dd>
          </dl>
        </section>
      </main>
    </div>
  );
}
