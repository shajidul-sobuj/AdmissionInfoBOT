import Link from "next/link";
import { starterSteps, type Uni } from "@/lib/catalog";
import type { PlanState } from "@/lib/plan";
import { Bubble } from "../bits";

/** What is left to set up. Gone once a unit is picked. */
export function Starter({ unis, plan }: { unis: Uni[]; plan: PlanState }) {
  const s = starterSteps(unis, plan);
  if (!s) return null;
  const steps = [
    { done: true, text: "জিপিএ দেওয়া" },
    { done: s.saved, text: "পছন্দের ভার্সিটি সেভ করা", href: "#results", link: "তালিকায় তারায় চাপো" },
    { done: false, text: "কোন ইউনিটে পরীক্ষা দেবে, টিক দেওয়া", href: s.pick ? `/u/${s.pick}#eligibility` : null, link: "ইউনিট বাছাই করো" },
  ];
  return (
    <section className="card card-pad mt-4" aria-labelledby="starter-h">
      <h2 id="starter-h" className="mb-2 text-lg font-semibold">
        রুটিন বানাতে আর {s.saved ? "একটা" : "দুইটা"} ধাপ
      </h2>
      <ol className="starter">
        {steps.map((t) => (
          <li key={t.text}>
            <Bubble result={t.done ? "yes" : "no"} label={false} />
            <span>
              {t.text}
              <span className="sr-only">{t.done ? ", হয়ে গেছে" : ", বাকি"}</span>
            </span>
            {!t.done && t.href && (
              <Link href={t.href} className="link link-row">
                {t.link}
              </Link>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
