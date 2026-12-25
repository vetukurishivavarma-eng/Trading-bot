# Progress
- [x] Core, simulator, synthetic replay, rules baseline, benchmarks
- [x] Live SEBI/RBI monitor, demo day, dashboard, exports, kill switch
- [x] Tests, benchmark, clean-install check
- [ ] Hosted AI run (blocked: needs a Groq free key)
- [ ] Real historical prices (blocked: needs a source you may use)
- [ ] 30-day forward test (blocked: needs the item above)
- [x] Source on GitHub: vetukurishivavarma-eng/Trading-bot
- [ ] Deploy to Render Free (blocked: needs approval)

Map: core (types, intake, rules), sim (ledger, risk), replay (tuning, reports), pipeline (live path), feeds, ai, server, static/.
Finding: the market gate never changed a trade in the synthetic replay, so it is unproven.
