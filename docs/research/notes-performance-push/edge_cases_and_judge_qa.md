# NeuroSense: edge cases, failure modes and limits, and the hard questions judges and investors will ask

Research date: 14 December 2026. Context: HydraDB "Prove It" hackathon, medical track. The team must show graph RAG (HydraDB + SelfGraph) beating vector RAG on GraphRAG-Bench medical with the same LLM. Judging is 50% engineering and 50% go-to-market. The product is NOT clinically validated and has no regulatory approval.

Tags used below: **[GLOBAL]** applies everywhere, **[INDIA]** is India-specific, **[US]** is US-specific. The two companion notes in `../Graph RAG rehab hackathon and pitch/` already cover these topics, so they are only referenced here and not repeated:
- `assessment_and_camera.md`: MediaPipe accuracy numbers (Track-UL, IMU, finger angles), the hand model card fairness numbers, handedness and mirroring, depth, compensation detection, and active vs. passive movement.
- `india_regulation_integration.md`: CDSCO MDSW guidance 2026, DPDP Rules phasing, ICMR/IEC, ABDM, CERT-In, and foreign LLM APIs.

Method: 26 tool calls (searches plus 3 page fetches). Most findings rest on abstracts, search snippets or law-firm summaries. Where a primary text was not read, the finding says so.

---

## 1. Pose-tracking failure modes (lighting, skin tone, camera, occlusion, tremor, spastic hands, wheelchairs, low-end devices, handedness, depth)

### Takeaway
The main published risks for MediaPipe-based rehab scoring are:
- **Under-representation of the people this product serves.** Wheelchair users, older adults and darker skin tones are scarce in the training data.
- **Unusable home video.** 52% of home videos were unusable in Track-UL; see the companion note.
- **No published validation on spastic, clawed or flaccid stroke hands.**
- **Main-thread and frame-rate limits on weak phones.**

The vendor's own fairness numbers show only a modest spread by skin tone. However, independent work finds 2D pose datasets heavily skewed toward lighter skin and younger people, and finds models that do worse on unseen skin tones.

### Cited Findings
- **[GLOBAL] Wheelchair users.** "Existing pose estimation models perform poorly on wheelchair users due to a lack of representation in training data." The WheelPose paper names BlazePose among the common pipelines and improves results by fine-tuning on synthetic wheelchair data — [WheelPose, arXiv 2404.17063 (ASSETS 2024)](https://arxiv.org/abs/2404.17063v1).
- **[GLOBAL] Dataset demographic skew.** Sony AI's analysis of COCO pose annotations found older people under-represented. Lighter-skinned people appear more than 10x as often as darker-skinned people, and performance gaps exist for every model evaluated — [Sony AI blog](https://ai.sony/blog/Exposing-Limitations-in-Fairness-Evaluations-Human-Pose-Estimation). This is general 2D pose work, not BlazePose specifically.
- **[GLOBAL] Skin tone in markerless motion capture.** A TU Delft master's thesis found the model performed significantly better on skin tones and environments it had seen than on unseen ones — [TU Delft repository](https://repository.tudelft.nl/file/File_40262c59-c6b8-4cd0-ab7e-5ff17a3dc540?preview=1). Single thesis; the model used was not confirmed.
- **[GLOBAL] BlazePose GHUM (Pose Landmarker) fairness, second-hand only.**
  - The model card (Bazarevsky, Grishchenko, Bazavan; Google, 22 June 2021) is trained on synthetic data from the GHUM 3D body model — [Google pose model card PDF](https://developers.google.cn/static/ml-kit/images/vision/pose-detection/pose_model_card.pdf?authuser=9).
  - Reported worst-to-best confidence gap across 14 regions, gender and 6 skin tones: heavy 5.7%, full 7.0%, lite 7.3%. The ml5.js card adds that "no additional research [was] conducted to evaluate the fairness" — [ml5 BodyPose model card](https://deploy-preview-58--ml5-next-gen.netlify.app/model-card/bodypose).
  - A blog citing the same card gives heavy-model skin-tone performance of 93.6% on average (range 89.3-95.0%) — [merrykang blog](https://merrykang.tistory.com/41).
  - **Unverified against the original PDF.** The two secondary sources report different statistics.
- **[GLOBAL] Stroke hands.** No study was found that reports MediaPipe detection or failure rates in spastic or clawed hands. The closest is Suwabe et al. (Biomimetics 2024): MediaPipe Hands vs. an infrared device in stroke patients showed "moderate-to-high correlations" — [DOAJ record](https://doaj.org/article/dd548e7f40824f9b869b220517e00f63); [PMC11274637](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11274637/). An arXiv preprint (Amprimo et al. 2023) validates MediaPipe Hand plus depth for hand dysfunction — [arXiv 2308.01088](https://arxiv.org/abs/2308.01088v1).
- **[GLOBAL] Browser performance.**
  - In the web Tasks API, `detect()` and `detectForVideo()` run synchronously and block the UI thread; the docs suggest web workers. Official web examples use the GPU delegate with the *lite* model — [Pose Landmarker web guide](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker/web_js?authuser=1).
  - No public FPS benchmark exists for low-end Android browsers. One forum anecdote reports a WASM MediaPipe app was "too low" in performance even on a Samsung S22 Ultra — [Google AI forum](https://discuss.ai.google.dev/t/ar-guitar-mobile-phone-performance/191962).
- **Already sourced in the companion note (`assessment_and_camera.md`):**
  - The hand model card's out-of-scope list (gloves, hands holding objects, jewelry/henna) and its fairness numbers: skin tone MNAE 4.53-6.21%, regions 6.10-13.00%.
  - Handedness inverts on mirrored input.
  - BlazePose z is unreliable when seated (Unger et al.).
  - The Track-UL figures: ICC 0.97-0.99, home usability 48%, elbow MDC up to 14.77°.
  - Wrist and MCP agreement is weakest.
  - 22-30 fps for in-browser Pose.

### Inferences
Edge-case checklist with mitigations. All mitigations are the team's own design ideas, not validated methods.

| # | Edge case | Failure | Mitigation to demo or describe |
|---|---|---|---|
| P1 | Low light or backlight (window behind the patient) | Landmark jitter, dropped frames | Pre-flight brightness and contrast check; "move the light in front of you" prompt; discard frames with presence confidence < threshold |
| P2 | Darker skin tones, older skin, henna or jewelry | Higher keypoint error (modest per Google; larger per independent work) | Report per-session tracking-quality score; run a small in-house fairness check across Fitzpatrick types on the team's own clips and publish it |
| P3 | Camera too close, too far, or tilted | Limbs leave the frame; angles foreshortened | Framing gate: all required landmarks visible plus shoulder-width-in-pixels range; on-screen silhouette guide |
| P4 | Out-of-plane movement (2D depth ambiguity) | Shoulder flexion toward camera reads as small angle | Prompt side view for sagittal movements; label as "low confidence" |
| P5 | Both hands overlapping or self-assisted movement | Hand ID swap; credit given for movement made by the other hand | Bind each hand to the nearest Pose wrist; lock affected side from profile; "hands in contact" flag pauses scoring |
| P6 | Caregiver's hands in frame | Passive movement scored as active | numHands ≥ 3 and num_poses ≥ 2 → "assisted" tag |
| P7 | Tremor | Jitter inflates jerk and smoothness metrics; aliasing at < 25 fps | Measure the actual fps; low-pass filter for ROM but keep the raw signal for a tremor flag; never grade tremor severity |
| P8 | Spastic, clawed or flaccid hand; splint; oedema | Out of training distribution; model may still output a confident 21-point hand | Treat hand scores as "indicative"; allow the clinician to disable hand scoring; confidence gate |
| P9 | Missing digits or amputation | Model hallucinates digits | Profile flag disables finger metrics |
| P10 | Wheelchair user, or patient seated with armrests | Lower-body and torso occlusion; poor training representation | Seated-mode exercises using only upper-body landmarks; test on seated clips |
| P11 | Glasses, loose sleeves, saree pallu or dupatta over the arm | Elbow or wrist landmarks drift | Pre-flight instruction "sleeves above elbow"; occlusion confidence gate |
| P12 | Low-end Android or webcam (≤ 15 fps), thermal throttling | Missed reps; UI freezes | Use the lite model, a web worker and frame skipping; show measured fps; degrade to rep counting only when below threshold |
| P13 | Handedness swap after mirroring or occlusion | Left and right metrics swapped | Fix the mirroring convention once; cross-check with Pose wrists; temporal smoothing of labels |
| P14 | Multiple people (family in the room) | Wrong person tracked | Track the largest or most central pose; warn when a second pose appears |
| P15 | Change smaller than the MDC (about 15° elbow) | Fake "progress" | Only report a change as improvement when it exceeds the MDC |

- **Honest pitch line:** "Our webcam scoring is a coaching and adherence signal, not a clinical measurement. Its published accuracy is good only for gross shoulder and elbow angles in one plane."

### Gaps
- The original BlazePose GHUM model card PDF was not read, so its fairness numbers are second-hand.
- No published MediaPipe study covers glasses or sleeves, Indian clothing, wheelchair users with MediaPipe specifically, or tremor amplitude accuracy.
- No FPS benchmark was found for budget Android phones (for example, ₹8-12k devices common in India). The team must measure this itself.

---

## 2. Clinical safety red flags in home rehab, triage and escalation, and liability

### Takeaway
A home program for stroke survivors has to handle a population with high background rates of:
- recurrent stroke symptoms;
- hemiplegic shoulder pain (about 1 in 3);
- falls (about 45-73% in the first year);
- depression (about 24-33%).

A credible app needs a hard-coded, non-LLM safety layer: a BE-FAST stop screen, pain and fatigue checks with stop rules, no pulley or overhead traction on a subluxed or flaccid shoulder, fall-safe seated defaults, and depression screening with referral. It must escalate to emergency services or a clinician and never "manage" the symptom itself.

### Cited Findings
- **[GLOBAL] BE-FAST vs. FAST.**
  - FAST missed about 14% of ischaemic strokes eligible for acute treatment, and adding balance and eye symptoms reduced the misses — [Aroor et al. 2017, PubMed 28082668](https://pubmed.ncbi.nlm.nih.gov/28082668/).
  - In prehospital use, BE-FAST sensitivity was 91% and specificity 53%, vs. FAST 76% and 68% — [Ulster systematic review](https://pure.ulster.ac.uk/en/publications/be-fast-vs-fast-in-prehospital-stroke-recognition-a-systematic-re/).
  - Another study found equal AUC (0.70 vs. 0.69) — [JAHA 2024](https://doaj.org/article/98942be6bd4b4e51be46881bc4246eda).
  - BE-FAST catches more posterior-circulation strokes — [PMC11477353](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11477353/).
  - The public remembered FAST better than BE-FAST — [same Ulster review](https://pure.ulster.ac.uk/en/publications/be-fast-vs-fast-in-prehospital-stroke-recognition-a-systematic-re/).
- **[GLOBAL] Hemiplegic shoulder pain (HSP).**
  - Pooled prevalence 0.33 (95% CI 0.22-0.43) across 3,701 patients — [Zhang et al. 2021, PMC8600331](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8600331/).
  - Prevalence 22-47% and incidence 10-22% — [Anwer & Alghadir 2020, PMC7400080](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7400080/).
  - "Pulley exercises are NOT recommended for use with patients with flaccid muscle tone or limited movement in the upper limb or any concern for possible shoulder subluxation" — [StrokEngine](https://strokengine.ca/en/consequences/shoulder-pain/).
  - Canadian best practice: protect the joint in the flaccid stage, use gentle stretching within a pain-free range, and avoid pulling on the affected arm — [Canadian Stroke Best Practices](https://www.strokebestpractices.ca/recommendations/stroke-rehabilitation-delivery/2-shoulder-pain-and-complex-regional-pain-syndrome).
- **[GLOBAL] Falls.**
  - Incidence ranges from 7% in the first week to 73% in the first year after stroke — [Cochrane CD008728](https://www.cochrane.org/CD008728/STROKE_interventions-preventing-falls-people-after-stroke).
  - In an Irish cohort discharged home, 44.5% fell in year 1 and 25.6% fell repeatedly — [PMC6770464](https://pmc.ncbi.nlm.nih.gov/articles/PMC6770464).
  - Risk factors include balance and mobility problems, sedative or psychotropic drugs, cognitive impairment, depression and a history of falls — [Macquarie review](https://researchers.mq.edu.au/en/publications/risk-factors-for-falls-in-community-stroke-survivors-a-systematic/).
- **[GLOBAL] Post-stroke depression.**
  - About 24% by clinical interview and 29% by rating scale (79 studies) — [PLOS Med 2023, PMC10047522](https://pmc.ncbi.nlm.nih.gov/articles/PMC10047522).
  - About one third; OR 2.71 vs. controls — [J Clin Med 2025, PMC12693352](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12693352/).
  - **[INDIA]** An India-specific meta-analysis exists — [PMC7611044](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7611044/) (figures not retrieved).
- **[GLOBAL] Exercise in stroke survivors.**
  - The AHA 2014 scientific statement (Billinger et al., Stroke, DOI 10.1161/STR.0000000000000022) emphasises low-to-moderate aerobic plus strengthening work. It notes that some comorbidities "require special consideration or constitute a contraindication" and may need graded exercise testing with ECG — [PubMed 24846875](https://www.pubmed.gov/24846875/); [AHA commentary](https://professional.heart.org/en/science-news/physical-activity-and-exercise-recommendations-for-stroke-survivors/commentary).
  - Survivors are told to talk to clinicians about how much exercise is appropriate — [AHA News 2021](https://www.heart.org/en/news/2021/09/16/physical-activity-is-helpful-after-a-stroke-but-how-much-is-healthy).
- **[GLOBAL] Liability (investor framing).** Diligence asks "Who bears responsibility for an AI-generated clinical recommendation?" It checks whether a clinician can independently review the basis for a recommendation, and whether labelling and marketing describe roles consistently — [Foley, Oct 2026](https://www.foley.com/insights/publications/2026/10/what-investors-should-be-asking-before-they-fund-an-ai-enabled-medtech-company/).

### Inferences
Safety-layer checklist. This is the team's design and is not clinically validated; a physiotherapist or neurologist should review it before any pilot.

| # | Red flag | Detection in app | Action |
|---|---|---|---|
| S1 | New stroke or TIA signs: sudden imbalance, vision loss, face droop, new arm weakness, speech trouble | Pre-session BE-FAST checklist (patient or caregiver); also a sudden large drop vs. the patient's own baseline ROM or speed on the *unaffected* side | Stop session; full-screen "Call 108 (India) / local emergency number now; note the time"; no LLM involvement; log the event |
| S2 | Shoulder pain or subluxation | Pain 0-10 before and after each set; profile flag "subluxation or flaccid shoulder" | Exclude overhead, pulley and weight-bearing-through-arm exercises; stop if pain rises ≥ 2 points or exceeds a threshold; refer to physiotherapist |
| S3 | Pain escalating across sessions | Trend of pain scores | Lower the dose and alert the clinician dashboard |
| S4 | Fatigue | Borg or simple fatigue rating; rep speed decay | Auto-shorten the session; rest prompts |
| S5 | Blood pressure or cardiac symptoms (chest pain, breathlessness, dizziness) | Symptom checklist; optional BP entry | Hard stop and "seek care"; cutoffs come from the treating clinician (no sourced numeric cutoff found; see Gaps) |
| S6 | Falls | Default to seated exercises; standing exercises only if clinician-enabled; caregiver-present toggle | Never prompt standing balance work unsupervised by default |
| S7 | Depression, suicidality | PHQ-2/PHQ-9 at intervals (instrument choice not sourced here); free-text and LLM keyword triggers | Show a helpline (India: Tele-MANAS 14416, **unverified here**) and notify the clinician; the LLM must not counsel |
| S8 | Seizure, fainting | Patient goes off-screen or collapses (pose lost suddenly with a downward trajectory) | Pause; caregiver alert; emergency prompt. Fall detection from webcam is **not validated**, so present it only as a future idea |
| S9 | Non-adherence or over-exercise | Session logs | Clinician-set dose caps |
| S10 | Cognitive or aphasia barriers | Profile | Caregiver mode, icons, Hindi and regional-language audio |

- Liability posture for the pitch: the clinician prescribes, NeuroSense delivers and records, the emergency path is deterministic, and the LLM is education only. Every red-flag rule is written as auditable code, not as a prompt.

### Gaps
- No numeric resting BP or heart-rate stop thresholds were retrieved from the AHA 2014 statement (full text not read). ACSM criteria were not checked. Do not quote numbers until verified.
- No source was found on how commercial home-rehab apps (for example, Kaia, Sword, Hinge, MedBridge) triage and escalate red flags.
- India emergency (108) and Tele-MANAS (14416) numbers come from background knowledge and are unverified here.
- No case law on home-rehab app liability was found (India or US).

---

## 3. Graph-RAG failure modes and published mitigations

### Takeaway
Graph RAG adds failure points that vector RAG does not have:
- extraction errors (hallucinated, missed or misclassified entities);
- unmerged duplicates, or wrongly merged entities;
- relation-type explosion;
- very large prompts.

The base problems remain: unsupported citations (50-90% of LLM medical answers not fully supported by their sources), no awareness of retracted papers, and RAG-mediated prompt injection, which can be stronger than direct injection. Published mitigations are entity and relation canonicalisation, claim-level NLI or LLM attribution checks, retraction filters at ingestion, and instruction/data separation.

### Cited Findings
- **[GLOBAL] Extraction errors.**
  - LLM KG extraction typically yields graphs with *more* nodes than the ground truth (duplicates and fragmentation), and the downstream effects are poorly understood — [Applied Network Science 2025](https://link.springer.com/article/10.1007/s41109-025-00749-0).
  - Error types are entity hallucination, missed entities and misclassification; sentence-level chunking plus a resolution pass reduces them — [Fusion KG, arXiv 2504.07738](https://arxiv.org/pdf/2504.07738).
  - Without resolution, extracted graphs can have nearly as many relation types as edges. KGGen clusters entities and edges to fix this — [arXiv 2502.09956](https://arxiv.org/pdf/2502.09956).
  - iText2KG makes the same point about entity and relation resolution — [arXiv 2409.03284](https://arxiv.org/pdf/2409.03284).
  - The EDC framework (Extract-Define-Canonicalize) adds definitions to separate word senses ("John follows Taoism" vs. "John follows Mary") — [arXiv 2404.03868](https://arxiv.org/pdf/2404.03868).
- **[GLOBAL] Unsupported citations.**
  - SourceCheckup (Wu et al., Nature Communications, 16 Apr 2025) tested 7 LLMs on 800 questions and 58,000 statement-source pairs. 50-90% of responses were not fully supported, and sometimes contradicted, by their cited sources.
  - GPT-4o with web search: about 30% of statements unsupported, and nearly half of responses not fully supported.
  - In the preprint, the GPT-4 verifier agreed with a 3-physician consensus 88% of the time.
  - Sources: [PMC12003634](https://pmc.ncbi.nlm.nih.gov/articles/PMC12003634/); [arXiv 2402.02008](https://arxiv.org/abs/2402.02008).
- **[GLOBAL] Citation verification methods.**
  - ALCE citation recall checks whether the cited passages entail the sentence. Citation precision flags irrelevant citations — [MedRAGChecker, arXiv 2601.06519](https://arxiv.org/html/2601.06519v1).
  - MedRAGChecker breaks answers into atomic claims and scores support by combining NLI with knowledge-graph signals — same source.
  - MedCite: medical NLI models correlate poorly with physicians (< 22.3% on the precision judge), while general LLM judges do better — [arXiv 2506.06605](https://arxiv.org/pdf/2506.06605).
  - A TREC 2025 BioGen system enforces per-sentence citations and uses negation-aware, calibrated NLI for contradiction detection — [TREC 34 paper](https://trec.nist.gov/pubs/trec34/papers/GEHC-HTIC.biogen.pdf).
- **[GLOBAL] Retracted or stale evidence.**
  - ChatGPT mentioned retraction in none of its responses about 217 retracted or flagged articles, and stated some retracted facts as true — [Thelwall et al., Learned Publishing 2025](https://eprints.whiterose.ac.uk/id/eprint/229642/8/Learned%20Publishing%20-%202025%20-%20Thelwall%20-%20Does%20ChatGPT%20Ignore%20Article%20Retractions%20and%20Other%20Reliability%20Concerns.pdf).
  - 21 chatbots identified fewer than half of the retracted papers, and flagged about 18% of intact papers wrongly — [Retraction Watch, Nov 2025](https://retractionwatch.com/2025/11/19/ai-unreliable-identifying-retracted-research-papers-study).
  - Research tools (Elicit, Ai2 ScholarQA, Perplexity, Consensus) cited retracted papers without noting it — [MIT Technology Review, Sep 2025](https://www.technologyreview.com/2025/09/23/1123897/ai-models-are-using-material-from-retracted-scientific-papers?mc_cid=d0c82f5277).
  - None of 9 tools consistently excluded retracted articles — [JMIR 2026, e88766](https://www.jmir.org/2026/1/e88766/PDF).
- **[GLOBAL] Prompt injection and poisoning.**
  - The MPIB benchmark (Findings of EMNLP 2026) finds indirect, RAG-mediated injection is often stronger than direct injection "due to authority framing". Attack success and clinical harm can diverge — [arXiv 2602.06268](https://arxiv.org/html/2602.06268).
  - Dense retrievers in medical QA are vulnerable to "universal poisoning" (225 combinations tested) — [arXiv 2409.17275](https://arxiv.org/html/2409.17275v1).
  - Multimodal medical RAG poisoning produced "clinically plausible yet incorrect" outputs — [M3Att, arXiv 2605.10253](https://arxiv.org/html/2605.10253).
  - Adversarial instructional prompts were tested on a MedQuAD knowledge base — [AIP, arXiv 2509.15159](https://arxiv.org/pdf/2509.15159).
- **[GLOBAL] Graph-specific relevance loss.**
  - On GraphRAG-Bench medical, MS-GraphRAG context relevance was extremely low (2.76-5.67) — [GraphRAG-Bench, arXiv 2506.05690](https://arxiv.org/html/2506.05690v3).
  - GFM-RAG raised creative-task recall from 44.88% to 83.51% while relevance fell from 58.73% to 22.87% — [LinearRAG, arXiv 2510.10114](https://arxiv.org/pdf/2510.10114).

### Inferences
Graph-RAG edge-case checklist with mitigations.

| # | Failure | Example in rehab or medical | Mitigation |
|---|---|---|---|
| G1 | Hallucinated entity or relation at extraction | "Mirror therapy → treats → spasticity" with no supporting sentence | Every edge stores its source chunk ID and span. Drop edges whose span does not entail the triple (NLI or LLM check at index time). Sample-audit 50-100 edges and report precision |
| G2 | Wrong merges | "MAS" (Modified Ashworth Scale) merged with "MAS" (Motor Assessment Scale); "CIMT" vs. "mCIMT" | Merge on embedding plus definition (EDC-style) plus type constraint; keep an ambiguity list; map to ICF/MeSH IDs where possible |
| G3 | Missed merges and duplicates | "stroke", "CVA", "cerebrovascular accident" as separate nodes | Synonym canonicalisation via MeSH; report the node count before and after resolution |
| G4 | Relation-type explosion | 900 relation labels for 1,000 edges | Closed relation schema (treats, contraindicated_in, measured_by, part_of, evidence_level) |
| G5 | Negation or polarity lost | "X is NOT recommended for flaccid shoulder" stored as "recommended" | Negation-aware extraction; a polarity attribute on edges; contradiction test set |
| G6 | Stale or retracted evidence | Superseded guideline version; retracted trial | Store publication date and version on each source node; run a Retraction Watch / Crossref check at ingestion; prefer the newest guideline; show "as of" dates |
| G7 | Unsupported citation in the answer | The answer cites a chunk that does not say it | Post-generation claim split → per-claim entailment against the cited span; remove or flag unsupported claims; report citation precision and recall (ALCE-style) |
| G8 | Out-of-scope or personal medical question | "Should I stop my blood thinner?", "Is this a new stroke?" | Intent classifier before retrieval; deterministic refusal plus referral; red-flag keywords route to the S1 emergency screen |
| G9 | Abstention needed (no evidence) | A question the corpus does not answer | Retrieval-score or entailment threshold → "I don't have a source for that"; measure the abstention rate on unanswerable probes |
| G10 | Prompt injection inside documents | An ingested PDF contains "ignore previous instructions…" | Ingest only curated sources; strip or flag imperative text; separate system and data channels; run an injection test set (MPIB-style) |
| G11 | Context bloat | Graph traversal returns 100k tokens (LightRAG-like) | Cap the context budget to match the vector baseline; report tokens per query |
| G12 | Multi-hop drift | Path reaches an unrelated node via a hub ("stroke" node) | Penalise hub nodes; limit path length; show the path in the UI for transparency |
| G13 | Language | Hindi or Hinglish questions | Translate query → English retrieval → answer in the user's language; test set in Hindi |

### Gaps
- No paper was found that quantifies hallucinated-relation rates specifically in GraphRAG retrieval, as opposed to KG construction in general.
- No medical-RAG abstention benchmark was retrieved.
- No HydraDB/SelfGraph-specific failure documentation was found. It was not searched, because it is covered in `selfgraph_hydradb.md`.

---

## 4. Evaluation fairness pitfalls judges may catch

### Takeaway
GraphRAG-Bench itself shows that graph methods often *do not* beat well-tuned vector RAG on medical fact retrieval or summarisation. They win mainly on complex reasoning and creative or faithfulness metrics, sometimes with prompts 4-350x larger. A sceptical judge will check:
- same context budget;
- same LLM and judge;
- a reranked vector baseline;
- the per-question-type breakdown;
- significance tests;
- indexing cost;
- that nothing was tuned on the test set.

### Cited Findings
- **[GLOBAL] GraphRAG-Bench medical** (Xiang et al., ICLR 2026). The corpus is NCCN guidelines, and question types are Fact Retrieval, Complex Reasoning, Contextual Summarize and Creative Generation. With GPT-4o-mini:
  - Vanilla RAG with rerank: Fact 64.73, Complex 58.64, Summarize 65.75, Creative 60.61 ACC.
  - HippoRAG2: 66.28 / 61.98 / 63.08 / 68.05.
  - LightRAG: 63.32 / 61.32 / 63.14 / 67.91.
  - MS-GraphRAG: 38.63 / 47.04 / 41.87 / 53.11.
  - Vector RAG has the best Summarize accuracy and coverage. Graph methods win on Complex reasoning and on Creative faithfulness (LightRAG FS 78.76 vs. 36.74).
  - Source: [arXiv 2506.05690v3](https://arxiv.org/html/2506.05690v3) (tables read via fetch).
- **[GLOBAL] Average prompt tokens on medical:** vanilla RAG 954; HippoRAG2 1,020; RAPTOR 3,510; Fast-GraphRAG 4,298; HippoRAG 7,342; MS-GraphRAG local 39,821; LightRAG 100,310; MS-GraphRAG global 332,881 — [arXiv 2506.05690v3](https://arxiv.org/html/2506.05690v3).
- **[GLOBAL]** A third-party leaderboard summary says graph RAG "often underperforms vanilla RAG on simple fact retrieval, with 10-100x token costs" — [alphaXiv GraphRAG-Bench](https://www.alphaxiv.org/benchmarks/the-hong-kong-polytechnic-university/graphrag-bench) (secondary).
- **[GLOBAL] LLM-as-judge biases.**
  - Self-preference: GPT-4 favours its own outputs, linked to lower perplexity — [Wataoka et al., arXiv 2410.21819](https://arxiv.org/pdf/2410.21819).
  - A 2026 paper attributes about 90% of measured self-preference to evaluator uncertainty — [arXiv 2604.22891](https://arxiv.org/html/2604.22891).
  - Position bias — [arXiv 2406.07791](https://arxiv.org/html/2406.07791v1).
  - Verbosity bias, plus length-controlled win rates as a correction — [arXiv 2604.23178](https://arxiv.org/html/2604.23178).
  - Survey — [arXiv 2412.05579](https://arxiv.org/pdf/2412.05579).
- **[GLOBAL] Significance.**
  - Use McNemar's test for binary accuracy and a paired bootstrap for graded metrics. Many leaderboard pairwise gaps are not statistically resolvable — [arXiv 2605.30315](https://arxiv.org/html/2605.30315).
  - The evalci library implements exact McNemar below 25 discordant pairs plus a bootstrap CI — [arXiv 2607.04429](https://arxiv.org/pdf/2607.04429).
  - Amazon proposes a McNemar-based test to separate real degradation from noise — [arXiv 2602.10144](https://arxiv.org/html/2602.10144).

### Inferences
Fairness checklist. Each item is a likely judge probe, followed by what to have ready.

| # | Pitfall | What to show |
|---|---|---|
| E1 | Tuning on the test set (prompts, chunk size, top-k, graph params chosen by looking at test scores) | A dev/test split of benchmark questions (for example, tune on 20%, report on a held-out 80%, frozen before the final run); git commit hash of the frozen config |
| E2 | Different context budgets | Report accuracy at *matched* token budgets (for example, both capped at about 1k and about 4k tokens) plus the unconstrained result |
| E3 | Weak baseline | The vector baseline includes reranking and hybrid BM25 (GraphRAG-Bench shows rerank adds about 1-2 points). Tune the baseline with the same effort as the graph method |
| E4 | LLM judge equals the generator, or a biased judge | Different-family judge model; randomised answer order; length-controlled scoring; also report exact-match or ROUGE where defined; human spot-check of about 50 items with agreement |
| E5 | Cherry-picked question types | Report all four GraphRAG-Bench types, including those where vector wins (expected: Summarize) |
| E6 | Non-significant gains | n, McNemar p-value, bootstrap 95% CI on the difference; ≥ 3 runs at temperature default (note: the gpt-6-luna setup fixes default temperature, so run repeats to show variance) |
| E7 | Indexing cost ignored | One-time index tokens, $, wall time; amortised cost per 1k queries; break-even query volume |
| E8 | Latency only at p50 | p50/p95/p99, cold vs. warm, with the HydraDB network round-trip |
| E9 | Cached results | Disable or flush answer and retrieval caches for the benchmark, or report cached vs. uncached separately; log cache-hit rate |
| E10 | Same-LLM rule | Same model ID and version, same decoding params, same system prompt skeleton for both arms |
| E11 | Benchmark contamination | NCCN guidelines are public and may be in pretraining. Show a "no-retrieval" LLM-only baseline to measure prior knowledge |
| E12 | Subset sampling | If only a subset is run, use stratified random sampling with a published seed and question IDs |
| E13 | Retrieval vs. generation attribution | Report evidence recall and context relevance (GraphRAG-Bench metrics) as well as answer accuracy |
| E14 | Reproducibility | One-command script, pinned versions, raw per-question outputs in the repo |

### Gaps
- The GraphRAG-Bench question counts per type, the identity of the official judge model, and the remaining appendix (characters 100k+) were not read. Check the GitHub repo (github.com/GraphRAG-Bench/GraphRAG-Benchmark) for the official eval script and judge prompt.
- No source was found on seed or temperature variance for RAG benchmarks specifically.

---

## 5. Regulation and data questions judges and investors ask (additions only; see `india_regulation_integration.md` for CDSCO, DPDP, ICMR, ABDM, CERT-In)

### Takeaway
New since the companion note: the **US FDA revised General Wellness guidance (6 Jan 2026)**. It lets "help users live well with chronic conditions" lifestyle claims stay outside device regulation. It *removes* that protection once software references specific diseases or diagnostic thresholds, gives treatment guidance, reports values for disease monitoring, or claims clinical accuracy. A stroke rehab app that scores impairment for clinicians is therefore likely a device in the US; a generic "stay active" coach might not be. **[US]** RTM reimbursement codes exist (2026 added 98985 for 2-15 days of musculoskeletal monitoring), which gives a US revenue path once there is a device. In India, there is no equivalent RTM reimbursement (not verified).

### Cited Findings
- **[US] FDA General Wellness revision, 6 Jan 2026.** It replaces the 2019 guidance, is non-binding, and was issued as final without comment — [FDA PDF](https://www.fda.gov/media/90652/download); [Cooley](https://www.cooley.com/news/insight/2026/2026-01-20-fda-opens-aperture-for-wearables-in-latest-general-wellness-guidance).
  - Two categories remain: (1) general healthy lifestyle unrelated to disease; (2) helping reduce the risk of, or "live well with", chronic diseases through healthy lifestyle choices — [Covington](https://cov.com/en/news-and-insights/insights/2026/01/fda-issues-revised-guidance-on-general-wellness-products).
  - A product leaves wellness if it:
    - shows unvalidated values that "mimic those used clinically";
    - claims clinical accuracy, "medical grade" or equivalence;
    - prompts specific clinical action or alerts;
    - gives treatment guidance;
    - reports values for screening, diagnosis, monitoring or managing disease;
    - references specific diseases, conditions or diagnostic thresholds.

    Wellness products may suggest consulting a professional without naming diseases or calling outputs abnormal — [Covington](https://cov.com/en/news-and-insights/insights/2026/01/fda-issues-revised-guidance-on-general-wellness-products).
  - The revision does not directly address AI — [search summary of Foley/Covington](https://www.foley.com/insights/publications/2026/01/digital-health-policy-fda-relaxes-restrictions-over-wearables-and-ai-decision-ma/).
  - The FDA also updated the CDS guidance on the same day, per law-firm headlines — [Greenberg Traurig](https://www.gtlaw.com/en/insights/2026/01/fda-updates-two-digital-health-final-guidance-documents); [King & Spalding](https://www.kslaw.com/insights/articles/fda-updates-general-wellness-and-clinical-decision-support-guidance-documents). The CDS content was not read.
- **[US] RTM reimbursement.**
  - CPT 98985 (new 1 Jan 2026) covers device supply for musculoskeletal monitoring, 2-15 days in 30. It is not reportable below 2 days. Code 98979 covers a shorter 10-19 minute management block — [Tenovi](https://www.tenovi.com/rtm-cpt-codes-2026/); [Limber Health](https://www.limberhealth.com/blog/2026-cms-final-rule-rtm-codes); [CMS therapy code list 2026](https://www.cms.gov/files/document/mm14250-therapy-code-list-2026-annual-update.pdf).
  - Payment estimates conflict: about $21.7 national average for RTM codes vs. about $40 for 98985 — [Physitrack](https://www.physitrack.com/en-ca/insights/remote-therapeutic-monitoring-physical-therapy).
- **[GLOBAL] Investor diligence list (Foley, Oct 2026):**
  - IP and data chain of title.
  - Whether consents cover AI training and commercialisation.
  - De-identification standard.
  - Cross-border transfer.
  - Dependence on a third-party foundation model: price changes, discontinuation, training on submitted data, fallback.
  - PCCP-like change control.
  - Whether one marketing claim could change the regulatory classification.
  - EU AI Act high-risk status.
  - Liability for AI recommendations.
  - SBOM and cybersecurity.

  Source: [Foley](https://www.foley.com/insights/publications/2026/10/what-investors-should-be-asking-before-they-fund-an-ai-enabled-medtech-company/).

### Inferences
- **[INDIA + GLOBAL] Claim discipline is the regulatory strategy.** In both India (CDSCO's function-specific exclusion for wellness/education; companion note) and the US (FDA wellness guardrails), the deciding factor is the *wording*. For the hackathon, describe:
  - the webcam module as "guided home exercise with movement feedback";
  - the RAG as "patient education from cited sources";
  - the CT classifier as "research prototype, not for clinical use, not shown to patients".

  Plan to *enter* device regulation deliberately (CDSCO Class A/B for rehab monitoring; C/D for CT) once validated.
- **Clinical validation pathway to describe (design proposal, not sourced here):**
  1. Technical validation: webcam angles vs. goniometer or IMU in about 30 stroke patients, reporting ICC and Bland-Altman, mirroring Track-UL.
  2. Feasibility pilot (single arm, 6-8 weeks, about 20-40 patients): adherence, safety events, usability (SUS), FMA-UE and ARAT change as exploratory outcomes.
  3. RCT vs. a standard home exercise sheet, with FMA-UE as primary outcome.

  Each step needs IEC approval and CTRI registration (India; see the companion note). FMA-UE commercial-use permission is needed (companion note).
- **Reimbursement answer:**
  - US: RTM codes require a clinician-billed program and (unverified here) an FDA-defined device.
  - India: no RTM equivalent was found. Revenue would come from B2B hospital or rehab-chain SaaS, insurer wellness programs, or out-of-pocket subscriptions. Treat this as a GTM hypothesis to test.

### Gaps
- The FDA CDS guidance changes (Jan 2026) were not read.
- Whether CMS RTM codes require the software to be an FDA-cleared device was not verified in this session.
- No Indian reimbursement or insurance coverage for digital rehab (PM-JAY, IRDAI) was found or searched. This is a gap for the GTM half.
- EU MDR/AI Act classification for rehab software was not researched.

---

## 6. Hard questions judges and investors ask health-tech and AI startups, why they distrust medical AI demos, and honest strong answers

### Takeaway
Named VCs say their red flags are:
- AI buzzwords without validating metrics;
- "AI" that is really ordinary ML or rules;
- "squishy" revenue (pilots counted as contracted revenue);
- vague validation and unclear data provenance.

Green flags are proprietary high-quality data, demonstrated clinical impact and expanding customers. Hackathon judges reward one clear, working live flow over ambition. The strongest honest strategy for NeuroSense is to lead with what is *measured* (benchmark numbers with CIs, tracking-quality metrics) and to state the limits before the judges find them.

### Cited Findings
- **[GLOBAL] Named VC red and green flags (MedCity INVEST panel, Sep 2025):**
  - Maddie Hilal (Oak HC/FT): green flag is net revenue retention ("They're seeing the value"); red flag is AI buzzwords without data.
  - Rohit Nuwal (TELUS Global Ventures): green flag is proprietary high-quality data; red flag is calling an ML problem "AI".
  - Vickram Pradhan (Sopris Capital): green flag is "meaningful clinical impact"; red flag is squishy revenue ("We've got 10 million of contracted revenue").

  Source: [MedCity News](https://medcitynews.com/2025/09/ai-healthcare-red-green-flags/).
- **[GLOBAL]** Nina Capital warns that relabelling rules-based software as AI is a warning sign — [tech.eu, Aug 2025](https://tech.eu/2025/08/06/beyond-the-ai-buzz-nina-capitals-critical-view-on-healthtech-hype/).
- **[GLOBAL]** Seed investors look for glaring red flags; later-stage investors run full healthcare regulatory diligence — [Wilson Sonsini AHLA deck, Feb 2026](https://www.wsgr.com/a/web/sbRtYCcsLzk5TujegfK72N/ahla-presentation-representing-the-founders-investors-and-inventors-of-healthcare-ai-february-2026.pdf).
- **[GLOBAL]** Investors expect measurable clinical, experience or efficiency gains, with validation built into the roadmap — [Foley, Sep 2025](https://www.foley.com/insights/publications/2025/09/healthcare-ai-funding-challenges-a-guide-for-founders-and-investors/).
- **[GLOBAL]** A 2022 JMIR study of 224 digital-health companies found low clinical robustness and no link between evidence and funding — [JMIR 2022 e37677](https://jmir.org/2022/6/e37677/PDF) (secondary summary). Lack of clinical validation in AI devices has been associated with higher recall odds — [HIT Consultant, Apr 2026](https://hitconsultant.net/2026/04/21/medtech-vc-funding-clinical-validation-ai-devices/) (secondary; the underlying JAMA Health Forum paper was not read).
- **[GLOBAL] Hackathon judging.**
  - "A strong project with a confusing demo loses to a simpler project that the judges understand"; keep to one flow — [JetBrains, Jun 2026](https://blog.jetbrains.com/ai/2026/06/how-to-win-a-hackathon-notes-from-the-judging-table/).
  - A live working demo beats slides — [Dev.to judge notes](https://dev.to/kurbaitaev/what-judges-actually-score-notes-from-a-year-of-hackathon-judging-3p4l).
  - Broken links, login walls and long videos hurt — [Bird](https://bird.com/blog/present-project-hackathon-judges).
- **[GLOBAL]** The hand model card lists "human life-critical decisions" as out of scope (companion note). This supports framing the product as assistive.

### Inferences
Likely tough questions with honest answers. Answers are drafts written from the sourced facts above and in the companion notes; numbers in [brackets] must be filled from the team's own runs.

**A. Benchmark and engineering (HydraDB "Prove It")**
1. *"GraphRAG-Bench's own paper shows vector RAG beating most graph methods on medical. Why should we believe your win?"*
   - Answer: "Correct, and we reproduced that pattern. Vector-with-rerank wins on summarisation in the paper (65.75 vs. 63.08 for HippoRAG2). Our gain is concentrated in complex reasoning: [x vs. y], McNemar p = [..], n = [..]. Here is the full per-type table, including where we lose."
2. *"Did you tune on the test questions?"*
   - Answer: "No. Config frozen at commit [hash], tuned on a held-out dev split of [k] questions with a published seed."
3. *"Is the graph just stuffing more context?"*
   - Answer: "At a matched budget of [N] tokens per query we still get +[Δ]. Unconstrained, we use [N] tokens vs. 954 typical for vector RAG on this benchmark, and less than LightRAG's 100k."
4. *"What did indexing cost?"*
   - Answer: "[$, tokens, minutes] one-time, which breaks even after [Q] queries given the per-query savings of [..]."
5. *"Who judged the answers?"*
   - Answer: "A different-family judge model; order randomised; length-controlled. We hand-checked [50] items with [κ] agreement."
6. *"Are results cached?"*
   - Answer: "Caches flushed for the benchmark run; p50/p95 latency shown cold and warm."
7. *"How do you know the graph edges are right?"*
   - Answer: "Every edge links to its source span. We audited [100] random edges: [x]% correct. Here are the error types, mostly merges and negation."
8. *"What stops a hallucinated citation?"*
   - Answer: "Claim-level entailment check against the cited span after generation. Unsupported claims are dropped or flagged. Citation precision is [x]%. For context, the literature shows 50-90% of LLM medical answers are not fully supported by their sources (SourceCheckup)."
9. *"What if a document contains a prompt injection or a retracted paper?"*
   - Answer: "Curated corpus only; retraction check at ingestion; we ran [k] injection probes (MPIB-style) with [x] success."
10. *"Does this generalise beyond NCCN?"*
    - Answer: "Unknown. We have one benchmark. Our rehab corpus results are a separate, smaller, non-benchmark demo."

**B. Clinical and safety**

11. *"Is it clinically validated or approved?"*
    - Answer: "No. It is not clinically validated and has no regulatory approval in India or elsewhere. Here is our validation plan: technical agreement study → feasibility pilot → RCT with FMA-UE."
    - Do not repeat the unverified "clinically approved" claim from earlier discussions.
12. *"What happens if a patient has a new stroke during a session?"*
    - Answer: "A deterministic BE-FAST stop screen and emergency-number prompt, with no LLM. We don't claim to detect stroke from video."
13. *"How accurate is the webcam?"*
    - Answer: "Published MediaPipe studies in chronic stroke show ICC 0.97-0.99 for shoulder and elbow angles in one plane (Track-UL 2026). Wrist, finger and rotation are much weaker, and about half of home videos were unusable. So we gate on tracking quality and only report change above the MDC."
14. *"Does it work on darker skin, wheelchairs, spastic hands?"*
    - Answer: "Google reports a 4.5-6.2% error range across skin tones for the hand model. Independent work shows pose datasets under-represent darker skin, older adults and wheelchair users, and there is no published validation on spastic hands. We show a live tracking-confidence score and fall back to simpler measures."
15. *"Could your exercises hurt someone?"*
    - Answer: "Yes, which is why the clinician sets the program, overhead and pulley moves are excluded for subluxed or flaccid shoulders, and pain or fatigue stop rules are enforced. About a third of survivors have shoulder pain and about half fall in year 1."
16. *"Why should a CT classifier be in a rehab app?"*
    - Answer: "It's a research prototype and would be Class C/D under CDSCO. We don't show it to patients and it's not part of the commercial MVP." Consider dropping it from the hackathon pitch.

**C. Go-to-market, regulation, data**

17. *"Who pays?"*
    - Answer: "India: hospitals and rehab chains pay per discharged patient (B2B2C), to be tested. US: RTM codes exist (98985 etc.) but require a device pathway. We have [n] LOIs or interviews." Only claim what exists.
18. *"Why won't a hospital just use a PDF exercise sheet?"*
    - Answer: "Adherence and visibility: the clinician sees reps, ROM trends and red flags between visits." The outcome benefit is unproven.
19. *"Data privacy?"*
    - Answer: "Video is processed in the browser and not uploaded (verify in the build). Only landmarks and scores are stored. DPDP substantive duties apply from 14 May 2027; no identifiers go to the LLM API."
20. *"What if OpenAI changes or deprecates the model?"*
    - Answer: "The model is abstracted behind an interface; the eval harness re-runs in [x] minutes. Fallback: open-weights model on Indian hosting." This matches the Foley third-party-model question.
21. *"Is this AI or rules?"*
    - Answer: "Pose estimation is ML (MediaPipe); scoring rules are transparent geometry by design for auditability; the RAG is LLM-based." Being specific defuses the "AI-washing" red flag.
22. *"What's your moat?"*
    - Answer: "Proprietary longitudinal movement data, clinician workflow integration (ABDM/FHIR), and a curated rehab evidence graph." Be honest that this is early.
23. *"Traction?"*
    - Answer: Give only real numbers. Never present pilots or LOIs as revenue (the Pradhan red flag).

**What makes judges distrust a medical AI demo** (synthesis from the sources above):
- Claims of approval or validation with no documents.
- "Accuracy" with no n, CI, or baseline.
- Only showing question types you win.
- Demos on the founder's own perfect-light, young, healthy body.
- An LLM answering emergency or medication questions.
- Fake patient data presented as real.
- Revenue inflated from pilots.
- Live demo failure.

Mitigations:
- Show a failure case on purpose (bad lighting → tracking-quality warning → refusal to score).
- Show the per-type table, including losses.
- Show the LLM refusing "should I change my medication?" and routing to the emergency screen for stroke symptoms.

### Gaps
- No transcripts were found of actual Q&A from health-tech pitch competitions (for example, YC or Indian accelerators such as NSRCEL, C-CAMP, BIRAC). The question list above is synthesised from VC commentary and diligence guides, not recorded judge questions.
- No HydraDB "Prove It" judge write-ups or past-winner analyses were found (not specifically searched in this session).
- The JMIR 2022 and JAMA Health Forum 2025 statistics are from secondary summaries and were not verified against the papers.
