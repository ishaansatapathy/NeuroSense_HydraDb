# UI/UX for Home Stroke Rehab Apps and Explainable Graph-RAG Answers (NeuroSense, HydraDB hackathon)

Scope note: research ran on a capped budget of about 15 tool calls. JMIR, ACM DL and stroke.org.uk returned 403 or empty pages to the fetcher, so several findings come from search-result abstracts and snippets rather than full text. These are marked "(snippet)". Treat numbers marked that way as needing a check before they go on a slide.

## Q1. Usability and adherence in home stroke tele-rehab: feedback, gamification, session length, reminders, progress visualisation

### Takeaway
Recent home stroke tele-rehab studies (2021-2026) consistently rate usability as acceptable to good, but adherence is variable and often low. Therapists tend to rate the systems more favourably than patients do. Technical friction is a direct cause of drop-off. Gamification helps engagement, but no head-to-head trial isolates its effect on adherence. Structure (prescribed programme, therapist check-ins, reminders) seems to matter more than the gamification itself.

### Cited Findings
- NEST multicenter feasibility study (JMIR Serious Games 2026): a home digital neurorehabilitation "ecosystem" with gamified upper-limb exercises and a smartphone app. Usability and user experience were rated positive, but adherence to home training was variable. The authors judged it feasible and well accepted (snippet). — [JMIR Serious Games 2026 e89968](https://games.jmir.org/2026/1/e89968)
- App-based telerehab programme after stroke (JMIR Rehab Assist Technol 2026): patients and therapists rated usability acceptable to good, with therapists scoring it higher than patients. One patient had low adherence (25-49%) and three had no adherence (<25%) (snippet). — [JMIR Rehabil Assist Technol 2026 e77090](https://rehab.jmir.org/2026/1/e77090)
- Gamified high-dose chronic-stroke home training (JMIR Serious Games 2025): therapists monitored remotely through a web application, with weekly telerehab sessions layered on top of the gamified training (snippet). — [JMIR Serious Games 2025 e69335](https://games.jmir.org/2025/1/e69335/XML)
- Single-case VirTele study (exergames + telerehab app, chronic stroke): complete adherence, with 48 sessions and about 33 h 15 min of active play. The authors note that technical difficulties directly affect adherence (snippet). — [JMIR Serious Games 2021 e26153](https://games.jmir.org/2021/3/e26153)
- Nonimmersive VR feasibility RCT after discharge: cites a prior asynchronous home exercise programme with 41% adherence and argues that structured programmes improve adherence over unguided exercise (snippet). — [JMIR Rehabil Assist Technol 2025 e64729](https://rehab.jmir.org/2025/1/e64729)
- A scoping-review protocol on gamification in mHealth rehab apps has been published, but no results were found, which suggests the gamification-adherence evidence base is still immature. — [JMIR Res Protoc 2025 e63600](https://www.researchprotocols.org/2025/1/e63600/)
- Delphi study (17 patients/caregivers + experts) on functional requirements for a stroke self-management app. The approved requirements were account creation, educational material, reminders and rehabilitation exercises, mostly upper-limb motor exercises. — [PubMed 36237440](https://pubmed.ncbi.nlm.nih.gov/36237440/)
- Systematic review: app types map onto specific stroke deficits (motor paresis, aphasia, neglect), and app development "should be carefully planned when targeting specific stroke deficits." — [PMC9872745](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9872745/)
- Qualitative study (12 stroke survivors, 11 physios): uptake of wearable-supported home exercise "will depend as much on their trust in the professional and relational competence of the physiotherapist as the technical issues of an app." — [Physiother Theory Pract 2023](https://informahealthcare.com/doi/full/10.1080/09593985.2023.2217987)
- A 2023 qualitative telerehab study found that text contact kept the therapeutic bond with the physiotherapist going over a six-month programme (snippet via search summary). — [Physiother Theory Pract 2023](https://informahealthcare.com/doi/full/10.1080/09593985.2023.2217987)
- Secondary figure (not verified at source): about 90% of rehab exercises are done at home unsupervised, and home-exercise non-adherence runs 50-70% in musculoskeletal populations. — [MDPI Sensors 2025 25(19):6239](https://www.mdpi.com/1424-8220/25/19/6239)

### Inferences
- For NeuroSense, the adherence story should be "structure + human link". Show a prescribed plan from the therapist, a daily reminder, and a visible therapist touchpoint, such as "Dr. X saw your session" or a short message. Gamification should not be the main lever. The 2023 qualitative work says patient trust runs through the physiotherapist.
- Keep sessions short and chunked. Most cited systems use short daily blocks plus weekly check-ins. A plausible default is 3-5 exercises in about 10-15 minutes with a visible "2 of 4 done" progress indicator. This is inference; no source gave an optimal session length.
- Technical friction kills adherence (VirTele). Webcam setup must be one step with an auto-framing check ("move back a little", with a silhouette guide) and graceful fallback if pose confidence drops.
- Progress visualisation: show patients a simple streak/calendar and one personal-best metric (e.g. "shoulder raise: 72° to 85° this week"). Avoid comparing them with norms or other users. This is inference, but it fits the 2016 dashboard study in Q5, where therapists used visualisations to engage patients.
- Therapists rate these systems higher than patients do. Usability testing should therefore weight the patient side, and the demo should show the patient view first.

### Gaps
- No trial isolating which gamification elements (points, badges, music, narrative) improve adherence in stroke specifically. Full text of the JMIR papers could not be fetched to get SUS values and session-length details.
- No source found giving an evidence-based optimal session length or reminder frequency for home upper-limb stroke rehab.

## Q2. Accessibility for hemiparesis, aphasia, visual neglect and cognitive load (WCAG + stroke-specific)

### Takeaway
The Stroke Association's Accessible Information Guidelines, from Herbert, Haw, Gregory et al. and user-tested with people with aphasia, are the main stroke-specific standard. They call for reduced text, sentence case, clear fonts and supportive images, and advise against boxed text. Little published work addresses one-handed or neglect-specific UI layout, so several recommendations here are inferences built on WCAG and neglect assessment research.

### Cited Findings
- The Stroke Association Accessible Information Guidelines were derived from work by Herbert, Haw and Gregory (with Brumfitt and Brown), user-tested with people with aphasia, and posted on the Stroke Association site in 2012. — [Stroke Association accessible information](https://www.stroke.org.uk/our-publications/accessible-information); [Herbert, Gregory & Haw 2018, Aphasiology (accepted ms)](https://eprints.whiterose.ac.uk/140934/1/Herbert%20Gregory%20%26%20Haw%20iterative%20paper%20accepted%20Nov%202018.pdf)
- The guidelines cover font style, letter case (sentence case recommended) and the use of images, plus five key steps and an emphasis on layout (secondary summary). — [Haw thesis 2017](https://etheses.whiterose.ac.uk/id/eprint/17991/1/CarolineHaw_Thesis_August2017.pdf)
- Stroke Association internal guidance: reduce text as much as possible, and avoid boxing text because it can interfere with reading (snippet). — [Stroke Association digital wiki](https://strokedigital.atlassian.net/wiki/x/DAAoCw)
- There is no agreed definition of "aphasia friendly", and aphasia-friendly versions tend to make material longer, because of more white space and images. — [Rose et al., PubMed 21682542](https://pubmed.ncbi.nlm.nih.gov/21682542/)
- Exemplar aphasia-friendly patient material: "Your communication after a stroke". — [Stroke Association PDF](https://www.stroke.org.uk/your_communication_after_a_stroke_guide.pdf); [Royal Devon NHS aphasia-friendly example](https://www.royaldevon.nhs.uk/media/k2cpk3mi/aphasia_friendly_-_aphasia.pdf)
- A survey of stroke aphasia apps found few that meet requirements for engagement, functionality, aesthetics and information quality. — [PMC9031062](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9031062/)
- Neglect: a tablet/touchscreen cancellation test (119 controls, 193 brain-damaged patients) found exploration disorders even in patients without clinically diagnosed neglect. This means the right-side bias can affect many stroke users, not just those formally diagnosed. — [PMC3275551](https://pmc.ncbi.nlm.nih.gov/articles/PMC3275551)
- iPad "Neglect App" cancellation tests were about as effective as paper tests in 16 right-hemisphere patients, and a tablet table-setting drag test was feasible and comparable to conventional tests. — [PMC6262901](https://pmc.ncbi.nlm.nih.gov/articles/PMC6262901); [PMC4714760](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4714760/)
- A tablet hemi-neglect game used Fitts' law (target size/distance) to analyse performance, which supports large, close targets. — [Aalborg Univ. paper](https://vbn.aau.dk/ws/files/213473065/PH15_HK_KH_DT_LPJpdf.pdf)
- WCAG 2.2 adds Target Size (Minimum) SC 2.5.8, with targets of at least 24x24 CSS px (AA), and keeps SC 2.5.5 Target Size (Enhanced) at 44x44 (AAA). It also adds Dragging Movements SC 2.5.7, which requires a single-pointer alternative to drag. — [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/) (standard text, not fetched this session)

### Inferences (actionable patterns for NeuroSense)
- **One-handed / hemiparesis:** never require two-handed gestures, drag, pinch or long-press. Use big single-tap buttons, aiming above the WCAG AAA 44px for primary actions (e.g. 64-72px "Start" / "Next"). The user's free hand may be the non-dominant one. Let the user choose a left or right-hand layout that docks the primary button bottom-left or bottom-right. Because the camera session needs the user away from the device, add hands-free control: voice ("start", "stop", "next", "repeat") plus auto-advance after a countdown. Also allow a "raise unaffected hand to pause" gesture detected by MediaPipe.
- **Aphasia:** one idea per screen, at most about 8-10 words per sentence, sentence case, at least 16-18pt (larger on TV/laptop), with an icon or short looping video next to every instruction, read aloud via TTS with a replay button. Don't put key text in bordered boxes, per the Stroke Association advice. Avoid medical jargon, so say "lift your arm" rather than "shoulder flexion". Numbers should be shown as digits plus a visual (a filling bar).
- **Visual neglect (usually left):** put critical controls, rep counters and alerts centre or right of centre. Never place sole-copy status information only on the left edge. Add a high-contrast left-edge anchor (a coloured bar) and an audio cue for events. Make layout mirroring a setting for right-neglect cases.
- **Low vision:** at least 4.5:1 contrast (WCAG AA), no colour-only error cues (pair red/green with an icon and a sound), and a dark-room-friendly mode because the camera view may be dim.
- **Cognitive fatigue:** linear flow, no nested menus, at most one decision per screen, explicit "Take a break" button, auto-save, and a session cap the therapist can set. The aphasia-friendly finding that such materials get longer implies "more screens, less per screen".
- **Caregiver mode:** a separate, denser caregiver/therapist view so the patient view stays minimal.

### Gaps
- Could not retrieve the full text of the Stroke Association guideline (403). Exact recommended font size and sentence-length limits are not verified here.
- No peer-reviewed source found on one-handed UI design for hemiparesis or on voice control usability with dysarthric/aphasic stroke users. Voice control is likely to have recognition problems with dysarthria and should be offered alongside buttons, not instead of them.
- No source found on NHS Accessible Information Standard specifics, and none was searched in depth.

## Q3. Real-time camera feedback design (skeleton overlay, ghost/target pose, rep counting, error cues)

### Takeaway
Evidence specific to webcam skeleton overlays for stroke patients is thin. Validation work supports MediaPipe for carefully chosen exercises, camera views and metrics. The one MediaPipe usability pilot found below scored only "marginal" on SUS, so a raw skeleton UI is not enough on its own. Motor-learning literature distinguishes knowledge of results (KR), the outcome or error to target, from knowledge of performance (KP), movement quality. Both are used in stroke VR.

### Cited Findings
- Chalmers 2026 thesis validated MediaPipe Pose against Qualisys mocap for home rehab monitoring. Its conclusion is that MediaPipe can be a useful low-cost component for selected tasks if exercise, camera view and metric definitions are chosen carefully. — [Chalmers ODR thesis](https://odr.chalmers.se/bitstreams/6e3607e0-8e8c-4f7f-b33e-c92bfab18210/download)
- TOSHFA (webcam + MediaPipe, 33 landmarks, VR low-back-pain rehab): a 20-person pilot gave a mean SUS of 47.4, which is "marginal" usability. — [arXiv 2601.17553](https://arxiv.org/html/2601.17553v1)
- "Digital mirror" stretching system (single RGB camera): a user study compared performance and motivation with and without live visual feedback alongside audio-visual guidance on a TV (snippet; direction of effect not verified). — [Visual Computer 2024](https://link.springer.com/article/10.1007/s00371-024-03450-y)
- Post-stroke VR pointing RCT: 20 post-stroke participants randomised to a KP group or a KR group (snippet; outcome not retrieved). — [Motriz / DOAJ](https://doaj.org/article/4e4bf905238949f88d14011cf1b8aa16)
- An early VR arm rehab system gave both KR (motor outcome) and KP (quality of pointing movement) feedback. — [PMC1920518](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1920518/)
- An AR vs PC game comparison found that AR couples visual and proprioceptive feedback, while PC play gives no visual feedback from the hand. This likely explains significantly poorer motor performance in PC play. In other words, seeing your own limb inside the feedback matters. — [PMC4698231](https://pmc.ncbi.nlm.nih.gov/articles/PMC4698231)
- Commercial precedent: Hinge Health's TrueMotion uses the device camera for on-screen form feedback, Kaia uses camera-based motion analysis with real-time feedback and no wearables, and Sword uses the "Phoenix" AI coach in-session with a PT owning the care plan. — [Physitrack comparison 2026](https://www.physitrack.com/insights/hinge-health-vs-sword-health); [CB Insights Kaia](https://www.cbinsights.com/compare/kaia-health-vs-sword-health)

### Inferences (actionable patterns)
- **Mirror the user's own video with a light overlay** (the AR finding favours showing the real limb). Draw only the joints relevant to the current exercise, e.g. shoulder-elbow-wrist on the affected side, not the full 33-landmark skeleton, which adds clutter.
- **Ghost/target pose:** a translucent target limb or a target arc/zone ("reach into the green band") is a KR cue that patients can read without language. Show a live angle gauge, a semicircle filling to a target, next to the limb rather than numbers in a corner.
- **Rep counting:** big central counter ("3 of 10") with a sound and a brief celebratory pulse per rep. Count partial reps generously, and auto-scale the target to the patient's baseline ROM (e.g. 80-90% of last session's best) so most reps "succeed".
- **Error cues:** at most one correction at a time, positively framed ("Try to keep your elbow straight"), shown once and spoken. Rate-limit to avoid nagging, e.g. no repeat within 10 s. Never flash red on every frame. Prefer KP comments after a set, not during every rep, to reduce cognitive load.
- **Compensation detection** (trunk lean, shoulder hike) is clinically meaningful and demo-worthy, e.g. "Keep your back against the chair". Log it for the therapist instead of only showing it to the patient.
- **Confidence handling:** when pose confidence drops, freeze the counter and show "I can't see your arm, move into the frame" with a silhouette guide. Never count or penalise on bad tracking. The Chalmers caveat about camera view applies here.
- **End-of-set summary:** one KR number (best angle today vs last time) plus one encouraging sentence. No scores below 50% shown in red.

### Gaps
- No stroke-specific study found that compares skeleton overlay vs ghost pose vs no-overlay on adherence or motivation. Could not confirm the result direction of the digital-mirror or KP vs KR studies.

## Q4. Competitor apps: UI/features/pricing and what reviewers say

### Takeaway
Hardware-based stroke hand rehab products (Flint MusicGlove/FitMi, Neofect Smart Glove) cost hundreds of USD up front. Software-only camera-based MSK platforms (Hinge, Sword, Kaia) are sold B2B through employers or payers without public prices. Clinician HEP tools (Physitrack) cost about $19-60 per practitioner per month, and cognitive/speech apps (Constant Therapy) cost about $30 per month. A webcam-only, stroke-specific, evidence-explaining product sits between these. Independent review data (complaints) was not retrievable in this session.

### Cited Findings
- Flint Rehab: MusicGlove for PC/Mac $369, MusicGlove with Tablet $569, MusicGlove + FitMi bundle $688 on one page. Other pages list a FitMi + MusicGlove with Tablet bundle at $949.99 and a PC/Mac bundle at $749.99, so pricing varies across pages. There is a 30-day refund and a 1-year warranty. — [Flint MusicGlove](https://flintrehab.com/musicglove-hand-therapy); [Flint bundle](https://flintrehab.com/bundle)
- Neofect Smart Glove: sensors (accelerometer + bend) measure forearm, wrist and finger movement with gamified training. The vendor cites significant Fugl-Meyer improvement vs conventional OT. No price found. Testimonials are only on the vendor site. — [Neofect Smart Glove](https://www.neofect.com/us/smart-glove); [Neofect reviews (vendor)](https://www.neofect.com/us/reviews)
- Constant Therapy (speech/cognitive, relevant to aphasia): $29.99/month with a 2-week free trial. — [Constant Therapy pricing](https://constanttherapyhealth.com/constant-therapy/for-patients/pricing/)
- Physitrack (clinician HEP + patient app + adherence tracking): about $23.99/practitioner/month base (AU/UK pages), $18.99 for 20+ practitioners, and a US list of $59.99/user/month (founder rate $39.99). Add-ons include AI scribe $14.99, Telehealth Pro $11.99, and US RTM $8 per active plan of care. — [Physitrack pricing](https://www.physitrack.com/pricing); [Physitrack AU](https://www.physitrack.com/en-au/pricing); [Physitrack comparison article](https://www.physitrack.com/insights/hinge-health-vs-sword-health)
- Hinge Health (NYSE-listed since May 2025): app exercise therapy plus TrueMotion camera form feedback, plus sensors/wearables. Sword Health: Phoenix AI coach in session with a PT accountable for the plan. Reports that Sword acquired Kaia in 2026 should be treated as unconfirmed. Kaia: computer-vision motion analysis with real-time feedback and no wearables. No public per-member prices; sold via employers/health plans. — [Physitrack Hinge vs Sword](https://www.physitrack.com/insights/hinge-health-vs-sword-health); [MobiHealthNews Sword acquires Kaia](https://www.mobihealthnews.com/news/sword-health-acquires-kaia-health-285m); [CB Insights](https://www.cbinsights.com/compare/hinge-health-vs-kaia-health)
- PHTI (Peterson Health Technology Institute) published an evaluation of virtual MSK solutions, relevant to payer value framing. — [PHTI Virtual MSK Executive Summary 2024](https://phti.org/wp-content/uploads/sites/3/2024/06/PHTI-Virtual-MSK-Solutions-Executive-Summary.pdf)
- UK G-Cloud listing: a computer-vision MSK programme at £500 including proprietary "Thrive Pad" hardware with built-in CV form correction. This is an example of public-sector procurement pricing. — [G-Cloud 15 pricing doc](https://assets.applytosupply.digitalmarketplace.service.gov.uk/g-cloud-15/documents/716924/941811835464257-pricing-document-2026-01-23-1322.pdf)
- Therapist-portal precedent: a Swiss telerehab platform with a therapist web portal was usability-tested with 8 post-stroke patients and 10 therapists. — [JMIR Rehabil Assist Technol 2025 e75907](https://rehab.jmir.org/2025/1/e75907)

### Inferences
- Positioning for the pitch: "no hardware (vs $369-950 gloves), stroke-specific (vs Hinge/Sword/Kaia, which are general MSK and B2B), and explains why each exercise is recommended (none of the competitors found surface evidence paths)."
- Comparable price anchors for the GTM slide are about $30/month consumer (Constant Therapy) and about $19-60/clinician/month (Physitrack). The India price point would need separate research.
- MindMotion (MindMaze) and Saebo were not covered in this session's searches.

### Gaps
- **Indian competitors (Physiotattva, Ekincare, others): no results returned.** Needs a dedicated search.
- No independent app-store or third-party review data found for Neofect, Flint, MindMotion or Saebo. All testimonials found were vendor-hosted. Complaints are unknown.
- MindMotion GO / MindMaze, Saebo and Rapael pricing were not found.
- Hinge/Sword/Kaia per-member pricing is not public.

## Q5. Explainable AI / evidence display for clinicians; graph visualisation; therapist dashboard essentials

### Takeaway
Clinicians trust and follow AI advice more when it comes with explanations. Explanations grounded in biomedical literature are a recognised way to calibrate trust, as opposed to explaining model internals. But explanations and confidence scores can also cause over-reliance, so the goal is calibrated trust, not maximum trust. Early graph-RAG work reports clinicians value provenance paths and prefer graph over text explanations, but this evidence comes from single studies and small samples. For dashboards, therapists use remote data mainly to see objective out-of-clinic activity and to engage patients.

### Cited Findings: XAI and trust
- CHI 2022 (Panigutti et al., "Understanding the impact of explanations on advice-taking"): clinicians took more advice from a CDSS that explained its suggestion, implying higher implicit trust in explaining interfaces. — [ACM DL 10.1145/3491102.3502104](https://dl.acm.org/doi/fullHtml/10.1145/3491102.3502104)
- CHI 2023 ("Harnessing Biomedical Literature to Calibrate Clinicians' Trust in AI Decision Support Systems"): proposes surfacing relevant biomedical literature as the explanation so clinicians can calibrate trust. The argument is to design information for intuitive trust calibration rather than explain model internals. This is the closest prior work to NeuroSense's citation-backed answers. — [ACM DL 10.1145/3544548.3581393](https://dl.acm.org/doi/fullHtml/10.1145/3544548.3581393)
- 2025 breast-cancer CDSS study: high AI confidence scores substantially increased trust but led to over-reliance and lower diagnostic accuracy. — [arXiv 2501.16693](https://arxiv.org/pdf/2501.16693)
- npj Digital Medicine 2025: explanations raised participant confidence but had no significant effect on trust or reliance, and clinicians varied widely. — [npj Digit Med 2025](https://www.nature.com/articles/s41746-025-02023-0)
- JMIR 2025 systematic review of trust in AI-CDSS among health workers: barriers are algorithmic opacity, insufficient training and ethics. Enablers are transparency, usability and clinical reliability. — [JMIR 2025 e69678](https://www.jmir.org/2025/1/e69678)
- XAI for CDSS literature review (2025) synthesising gaps. — [MDPI Informatics 12(4):119](https://www.mdpi.com/2227-9709/12/4/119)

### Cited Findings: graph / provenance display
- HEAL-RAG (2025/26): provenance-aware reasoning pathways linking recommendations to specific evidence sources. Clinicians rated them 4.6/5 for verifying recommendations against source evidence. This was a single blinded review and needs replication. — [MDPI Algorithms 19(11):992](https://www.mdpi.com/1999-4893/19/11/992)
- University of Lisbon thesis user study: participants preferred graph-visualisation explanations over text for correctness, clarity and trustworthiness (small-scale studies). — [ULisboa repository](https://repositorio.ulisboa.pt/server/api/core/bitstreams/cc031eb8-accd-4a80-90b6-4b8d67e116e5/content)
- 2026 preprint on evidence-traceable temporal KGs: the plain document-RAG arm returned no verifiable citations. Quality-tiered KGs give a built-in confidence signal that text RAG lacks. — [arXiv 2604.17114](https://arxiv.org/html/2604.17114)
- Graph AI in Medicine review: graph structure offers inherent user-focused explainability, and medical professionals gave positive feedback on path-based explanations in a drug-repurposing study. — [arXiv 2310.13767](https://arxiv.org/pdf/2310.13767)
- KGRAG-Ex: explains KG-RAG answers via graph perturbations, i.e. which nodes/paths changed the answer. — [arXiv 2507.08443](https://arxiv.org/pdf/2507.08443)
- RAG-evaluation traceability work embeds KG node IDs in contexts and renders interactive pyvis graphs so evaluators can visually verify the path taken. — [Springer 2025 chapter](https://link.springer.com/content/pdf/10.1007/978-981-95-3141-7_13.pdf)
- Counterpoint: a controlled evaluation found no reliable accuracy gain from graph augmentation on document QA. Graph facts often restated retrieved text. — [arXiv 2607.16604](https://arxiv.org/pdf/2607.16604)

### Cited Findings: therapist dashboard
- Therapists (N=8) evaluating a web dashboard of wearable upper-limb movement data (think-aloud + interviews) used the visualisations to get objective data on activity and exercise outside the clinic and to engage patients in rehab. — [PMC5454558, JMIR Rehab 2016](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5454558/)
- Remote wearable activity monitoring was considered useful but not widely adopted. Therapists cited patients' lack of knowledge/skills as a barrier. — [Physiother Theory Pract 2023](https://informahealthcare.com/doi/full/10.1080/09593985.2023.2217987)
- MiGo Tracker trial: remote monitoring of home exercise after stroke (registered trial). — [NCT06752707](https://clinicaltrials.gov/study/NCT06752707)
- Gamified home programme monitored via a therapist web app with weekly telerehab sessions. — [JMIR Serious Games 2025 e69335](https://games.jmir.org/2025/1/e69335/XML)

### Inferences: evidence display pattern for NeuroSense graph-RAG
- **Answer first, path second, graph third (progressive disclosure).** Lead with a 1-2 sentence answer. Below it, show one "path card" per supporting chain as a horizontal chip row: `[Measured: shoulder flexion 62° (L), below 90° target] -> [Impairment: reduced shoulder flexion] -> [Exercise: assisted arm raise] -> [Evidence: Author Year, RCT, n=..]`. Put a full interactive graph behind "Show graph". Full force-directed graphs (Neo4j Bloom-style) are better for exploration than for a trust decision, and large ones clutter. Keep the default view to 3-7 nodes. This pattern fits the CHI 2023 literature-as-explanation approach and the HEAL-RAG pathways.
- **Each evidence chip shows:** study design badge (SR/MA, RCT, cohort, expert guideline), year, sample size, an evidence-strength label (GRADE-style High/Moderate/Low/Very low if available, else design-based), a one-line quoted snippet from the abstract, and a DOI/PubMed link. Do not invent GRADE levels: if the source didn't grade it, label it "not graded" and show the design.
- **Provenance of patient data:** the first node in the path should be the camera measurement with date, session ID and tracking confidence. That makes the chain auditable from data to recommendation, which is the thing that separates NeuroSense from plain text RAG (see arXiv 2604.17114).
- **Uncertainty without over-reliance:** show qualitative confidence ("Strong / Limited / Conflicting evidence") and the count of supporting vs contradicting papers, not a single big % score. The 2025 breast-cancer study shows big confidence numbers drive over-reliance. Show "what this doesn't cover" (e.g. "No evidence found for patients with shoulder subluxation") when retrieval returns nothing.
- **Clinician control:** every recommendation gets Accept / Modify / Reject plus an optional reason. This gives calibrated trust and generates feedback data to show the judges.
- **Visual encoding:** colour nodes by type (patient measurement / impairment / exercise / evidence) with icons and labels, so meaning is never carried by colour alone. Edge labels should use verbs ("measured as", "targets", "supported by").

### Inferences: therapist dashboard essentials
- **Patient list triage:** each row shows adherence this week (sessions done / prescribed), ROM trend sparkline for the key joint, and a flag icon. Sort by "needs attention" by default.
- **Alerts:** missed 3+ days, ROM regression beyond a threshold, frequent compensation detected, pain/fatigue self-report. Tune thresholds conservatively to avoid alert fatigue.
- **Patient detail:** ROM over time per joint with target line, reps and quality per session, clips or snapshots of flagged reps (privacy-permitting), and the AI recommendation panel with path cards.
- **Prescribe/adjust:** drag-free editor with exercise library, sets/reps/target angle and auto-progression toggle. A "Why this exercise?" link opens the evidence path.
- **Relational features:** a quick message/voice note to the patient, since the qualitative studies found the PT relationship drives adherence.

### Inferences: 3-minute demo-worthy UI
- Live webcam segment (about 40 s): the patient view with a mirrored video, affected-arm joints only, a target arc filling, a big rep counter and a single spoken positive cue. Show a compensation catch ("keep your back straight").
- Click-through (about 40 s): the session ends and the therapist dashboard updates in real time with a new ROM point and a flag.
- Graph-RAG moment (about 60 s): the therapist asks "Why was assisted arm raise recommended for this patient?" The answer streams in, then path cards animate in left to right (measurement, impairment, exercise, RCT citation with snippet and evidence badge). Then "Show graph" reveals a small 5-7 node subgraph. Contrast it side by side with a plain vector-RAG answer that has no traceable path, which fits the HydraDB graph-vs-vector theme.
- Accessibility flash (about 10 s): toggle aphasia-friendly mode (icons + TTS) and left/right-hand layout to show the design is stroke-specific.
- Close with a business slide (pricing anchors from Q4).

### Gaps
- Could not fetch full text of the CHI 2022/2023 papers (ACM 403), so specific UI layouts used there are not described here.
- No study found that directly tests GRADE badges or evidence-level display in a CDSS UI on clinician trust. The recommendation to show the design/GRADE level is inference.
- No empirical comparison found of Neo4j Bloom-style full graphs vs path cards for clinicians. The progressive-disclosure recommendation is inference.
- No study found specifically on physiotherapist requirements for a camera-based (vs wearable) home-rehab dashboard.
