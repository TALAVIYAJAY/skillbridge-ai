export default function HomePage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-6">
      <div className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-3 inline-flex items-center rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
          Setup Ready
        </div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          SkillBridge AI
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">
          Conversational AI assistant with grounded knowledge-base RAG,
          resume-to-job matching, token and cost tracking, and sentiment
          analytics.
        </p>
        <div className="mt-6 grid grid-cols-1 gap-3 text-xs text-slate-600 sm:grid-cols-3">
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <div className="font-semibold text-slate-800">Scope 1</div>
            <div className="mt-1">Grounded KB chat + cost tracking</div>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <div className="font-semibold text-slate-800">Scope 2</div>
            <div className="mt-1">Resume analysis + job matching</div>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <div className="font-semibold text-slate-800">Scope 3</div>
            <div className="mt-1">Feedback, sentiment &amp; analytics</div>
          </div>
        </div>
      </div>
    </main>
  );
}
