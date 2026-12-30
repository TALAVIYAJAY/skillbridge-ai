"use client";

import { Briefcase, ExternalLink, MapPin, Sparkles } from "lucide-react";
import type { JobMatch } from "@/types/app";

export function JobCards({ jobs }: { jobs: JobMatch[] }) {
  if (!jobs || jobs.length === 0) return null;

  return (
    <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
      {jobs.map((job) => {
        const hasScore = job.match_score > 0;
        const scoreClass =
          job.match_score >= 75
            ? "bg-emerald-100 text-emerald-800"
            : job.match_score >= 55
            ? "bg-amber-100 text-amber-800"
            : "bg-slate-100 text-slate-700";

        return (
          <div
            key={job.apply_url}
            className="flex flex-col justify-between rounded-xl border border-[#e9edef] bg-[#f8fafc] p-3 transition hover:border-[#008069]/40"
          >
            <div>
              <div className="flex items-start justify-between gap-2">
                <h4 className="text-[13px] font-semibold leading-snug text-[#111b21]">
                  {job.title}
                </h4>
                {hasScore && (
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold ${scoreClass}`}
                  >
                    {job.match_score}% match
                  </span>
                )}
              </div>

              <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[#54656f]">
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3 w-3" />
                  {job.location}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Briefcase className="h-3 w-3" />
                  {job.experience}
                </span>
                <span className="rounded bg-white px-1.5 py-0.5 text-[10px] capitalize ring-1 ring-[#e9edef]">
                  {job.mode}
                </span>
              </div>

              {job.why_it_fits && (
                <p className="mt-2 flex items-start gap-1 text-[11px] leading-snug text-[#3b4a54]">
                  <Sparkles className="mt-0.5 h-3 w-3 shrink-0 text-[#008069]" />
                  <span>{job.why_it_fits}</span>
                </p>
              )}

              {(job.matched_skills?.length > 0 || job.missing_skills?.length > 0) && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {job.matched_skills?.slice(0, 3).map((sk) => (
                    <span
                      key={sk}
                      className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-700"
                    >
                      + {sk}
                    </span>
                  ))}
                  {job.missing_skills?.slice(0, 2).map((ms) => (
                    <span
                      key={ms}
                      className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-700"
                    >
                      Gap: {ms}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="mt-2.5 flex items-center justify-between border-t border-[#e9edef] pt-2">
              <span className="text-[10px] text-[#667781]">
                {job.experience_fit || "Match"}
              </span>
              <a
                href={job.apply_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded-lg bg-[#008069] px-2.5 py-1 text-[11px] font-medium text-white transition hover:bg-[#006e5a]"
              >
                Apply
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </div>
        );
      })}
    </div>
  );
}
