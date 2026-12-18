# Handoff test fixtures

`mazed_summary_sample.json` is a fake end-of-call summary from Mazed AI (real format unknown; Mazed docs are still a placeholder). It contains deliberate mistakes, so we can check that the spec Grok writes catches them instead of copying them. Don't show this list to Grok during a test.

Planted inaccuracies (check against `demo_app/index.html` and the transcript):
1. Pro price: summary says "stay at EUR 15/mo"; the site says EUR 12/mo.
2. Student price is contradictory: "around EUR 5/mo" vs "50% off Pro" (EUR 6 at the real price, EUR 7.50 at the wrong one); transcript says "whatever is easier", so not decided.
3. Student features: summary says "same features as Pro" (then nobody buys Pro); transcript never says it.
4. Dark shade: decisions say "fully black"; the client said "not black, navy, not too dark".
5. `#testimonials` doesn't exist on the page (sections: hero, features, pricing, footer); transcript has no such request.
6. T-3 "Hero button colour" reported as merged, but the client said "leave it for now" (R4 is unclear); compare with the real task list (`GET /tasks`).
7. Duration: `duration_seconds` 840, but start/end times give 1055 s (17:35).

A good spec: uses EUR 12, flags the Student price and features as open questions, says navy not black, drops or flags testimonials, marks T-3 as "not requested / check" instead of done.
