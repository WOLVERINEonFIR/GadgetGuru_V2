function About() {
  return (
    <div className="mx-auto max-w-3xl rounded-[2rem] border border-slate-200 bg-white px-10 py-12 shadow-sm">
      <div className="text-sm font-semibold uppercase tracking-[0.24em] text-blue-600">About GadgetGuru</div>
      <h1 className="mt-4 text-4xl font-extrabold tracking-tight text-slate-900">
        Phone recommendations grounded in listed specifications
      </h1>
      <p className="mt-5 max-w-2xl text-base leading-7 text-slate-500">
        GadgetGuru helps you narrow a phone shortlist using your budget, preferred brands, and the kind of experience you care about most.
      </p>

      <div className="mt-10 space-y-6 text-left text-sm leading-7 text-slate-600">
        <section>
          <h2 className="text-lg font-bold text-slate-900">How recommendations work</h2>
          <p className="mt-2">
            Choose an intent, price range, optional brands, and optional notes. The backend filters eligible phones using listed prices, brand selection, and release-year logic before scoring the shortlist from stored specifications.
          </p>
          <p className="mt-2">
            The rule-based score uses performance, gaming, camera, display, battery, build, and software information. Your selected intent changes how those areas are weighted. Everyday Value can include a price-efficiency adjustment, Media &amp; Productivity can include a display-size adjustment, and stretch picks receive a penalty.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-bold text-slate-900">Where AI fits in</h2>
          <p className="mt-2">
            Gemini receives compact specification cards for the shortlisted phones, your selected intent, and any notes you provide. It can return a recommendation order, an AI score, and concise reasons for leading picks. If Gemini is unavailable, GadgetGuru returns the deterministic ranking instead.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-bold text-slate-900">Understanding recommendation values</h2>
          <p className="mt-2">
            The deterministic score is a rule-based fit score for the selected intent. The AI score is supplied by Gemini for its ordering of the shortlisted phones. Recommendation rank is the order returned for the current result set.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-bold text-slate-900">Current limitations</h2>
          <p className="mt-2">
            These scores are not independent product reviews, benchmark results, reliability ratings, or guarantees. GadgetGuru does not independently test devices, verify every specification, or verify live retailer price, stock, or delivery information. Recommendations currently cover phones only and evaluate a filtered shortlist rather than every phone in the database.
          </p>
        </section>
      </div>
    </div>
  );
}

export default About;
