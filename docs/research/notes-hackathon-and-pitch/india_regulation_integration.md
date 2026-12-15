# What a large Indian healthcare institution will expect from NeuroSense: regulation, integration and security

Research date: 13 December 2026. Scope: India. Product: NeuroSense. It screens head CT slices for stroke (an AI classifier, research grade), recommends post-stroke hand/arm exercises, scores exercises from a webcam (MediaPipe in the browser), stores data in PostgreSQL, and has an LLM assistant (OpenAI API) that answers rehab questions from cited documents.

Method note: 18 tool calls were used. The most important primary documents were the CDSCO final MDSW guidance PDF and the DPDP Rules Gazette text. I could not read them in full: the CDSCO PDF is a scanned image and its text layer did not extract. Many points below therefore rest on law-firm or vendor summaries. Each such point is labelled, and the **[LAW]**, **[GUIDANCE]** and **[INTERPRETATION]** tags separate binding law, non-binding regulator guidance, and commentary.

---

## 1. CDSCO regulation of software as a medical device (MDR 2017)

### Takeaway
CDSCO issued a **final** "Guidance Document on Medical Device Software" (Doc No. CDSCO/MD/GD/MDSW/01/2026) by circular dated **21 July 2026**. It followed a draft of 21 October 2025. It adds no new licensing pathway: software with a medical purpose is classed A to D under the First Schedule of MDR 2017 and licensed through the existing routes. The NeuroSense CT stroke-screening function is almost certainly a regulated device, likely Class C or D depending on the claim. The exercise and wellness parts and the LLM may be excluded or low class, depending on how the claims are worded. The guidance says exclusion is decided "function-specific rather than product-specific".

### Cited Findings
- **[GUIDANCE, final]** CDSCO issued the final Guidance Document on Medical Device Software, Doc No. CDSCO/MD/GD/MDSW/01/2026, by circular dated 21 July 2026 under MDR 2017 — [Nishith Desai Associates, "From Code to Compliance", 3 Aug 2026](https://www.nishithdesai.com/research-and-articles/hotline/pharma-healthcare-update/from-code-to-compliance-decoding-indias-medical-device-software-guidance-15623); official PDF: [CDSCO](https://www.cdsco.gov.in/opencms/export/sites/CDSCO_WEB/Pdf-documents/Guidance-document-on-Medical-Device-Software-under-MDR-2017.pdf). Also reported by [Emergo by UL](https://www.emergobyul.com/news/india-cdsco-finalizes-guidance-medical-device-software) and [Digital Health News](https://www.digitalhealthnews.com/cdsco-unveils-final-medical-device-software-guidance-bringing-greater-regulatory-clarity-for-digital-health-innovators).
- **[GUIDANCE, draft, superseded]** The draft guidance is dated 21 October 2025 — [CDSCO draft PDF](https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2018/UploadPublic_NoticesFiles/Draft%20guidance%20document%20on%20Medical%20Device%20Software%2021%2010%202025.pdf).
- **[INTERPRETATION]** The guidance "does not create any new regulatory requirements". It clarifies the existing MDR 2017 rules — [Cyril Amarchand Mangaldas blog, 29 Jan 2026 (on the draft)](https://corporate.cyrilamarchandblogs.com/2026/01/medical-device-as-software-has-cdsco-guidance-changed-the-rules/). CDSCO also said it reflects current practice and adds no new controls — [search summary of multiple reports, incl. BioSpectrum](https://www.biospectrumindia.com/public/news/16/28210/cdsco-releases-guidance-document-on-medical-device-software.html).
- **[GUIDANCE]** Scope: covers software that meets the MDR "medical device" definition, including IVD software and AI/ML software. It **excludes** software "intended solely for general wellness, fitness, education or training". It also excludes software limited to data transfer, storage, archival or formatting. "The exclusion is function-specific rather than product-specific." Image analysis to aid diagnosis, quantification of physiological parameters for clinical decisions, and real-time patient monitoring bring a function into scope — [Nishith Desai, 3 Aug 2026](https://www.nishithdesai.com/research-and-articles/hotline/pharma-healthcare-update/from-code-to-compliance-decoding-indias-medical-device-software-guidance-15623). Hospital and lab information systems are out of scope unless a function serves a medical purpose — [Evysaif consultancy blog, as of 12 Aug 2026](https://evysaif.com/blog/cdsco-medical-device-software-guidance/).
- **[GUIDANCE]** The final text drops the draft's SaMD/SiMD labels. Software that drives or influences hardware takes the hardware's class. Standalone software is classed with a matrix of information significance against the severity of the healthcare situation — [Nishith Desai, 3 Aug 2026](https://www.nishithdesai.com/research-and-articles/hotline/pharma-healthcare-update/from-code-to-compliance-decoding-indias-medical-device-software-guidance-15623).
- **[GUIDANCE, per secondary source; unverified against PDF]** Matrix as reported:
  - "treat or diagnose": D (critical), C (serious), B (non-serious)
  - "drives clinical management": C, B, A
  - "informs clinical management": B, A, A

  Non-clinical users in a serious situation without specialist support may be treated as critical. CDSCO publishes a list of classified MDSW, and classification determinations can be requested via the MD Online portal — [Evysaif](https://evysaif.com/blog/cdsco-medical-device-software-guidance/).
- **[LAW, MDR 2017, per secondary sources]** Licensing authorities split by class and activity:
  - State Licensing Authority: Class A and B manufacture.
  - Central Licensing Authority (CDSCO): Class C and D manufacture, all imports, test licences and new-device permissions.
  - Non-sterile, non-measuring Class A devices use registration.

  Sources: [Cyril Amarchand, 29 Jan 2026](https://corporate.cyrilamarchandblogs.com/2026/01/medical-device-as-software-has-cdsco-guidance-changed-the-rules/); [Evysaif](https://evysaif.com/blog/cdsco-medical-device-software-guidance/).
- **[LAW, per secondary source; unverified]** For non-IVD software with no predicate:
  - Clinical investigation permission via Form MD-22, granted as MD-23.
  - Then permission to market via MD-26, granted as MD-27. Evysaif's wording ("clinical investigation permission via MD-23 (granted as MD-23 grant)") looks garbled. My reading that the application form is MD-22 comes from background knowledge and is unverified.
  - Test licences are applied for on the National Single Window System (nsws.gov.in). Everything else goes through CDSCO MD Online (cdscomdonline.gov.in).
  - Serious adverse events and recalls must be reported within 15 days.
  - A post-market surveillance (PMS) plan is submitted with the application.

  Source: [Evysaif](https://evysaif.com/blog/cdsco-medical-device-software-guidance/).
- **[GUIDANCE] AI-specific requirements:**
  - Applicants describe the methodology (rule-based, ML, neural network, fixed or adaptive) and the degree of autonomy, and disclose the sources of training, validation and test data.
  - Named risks include bias, explainability, drift, generalisability and **hallucination**.
  - Models trained or validated abroad may need justification and **validation on representative Indian populations**.
  - An Algorithm Change Protocol (ACP) may be required.

  Source: [Nishith Desai, 3 Aug 2026](https://www.nishithdesai.com/research-and-articles/hotline/pharma-healthcare-update/from-code-to-compliance-decoding-indias-medical-device-software-guidance-15623). Reported ACP contents are: data management, performance monitoring, statistical analysis, retraining, update and rollback plans. Minor changes are notified; major changes (new claims, new input types) need prior approval — [Evysaif](https://evysaif.com/blog/cdsco-medical-device-software-guidance/). "ACP approval does not, by itself, constitute regulatory approval of the software" — [Cyril Amarchand, 29 Jan 2026](https://corporate.cyrilamarchandblogs.com/2026/01/medical-device-as-software-has-cdsco-guidance-changed-the-rules/).
- **[GUIDANCE]** QMS over the full software lifecycle: domestic manufacturers submit an undertaking. Conformity to BIS or notified standards is expected, otherwise ISO/IEC standards. Cybersecurity, interoperability and consent-based data governance are highlighted — [Nishith Desai](https://www.nishithdesai.com/research-and-articles/hotline/pharma-healthcare-update/from-code-to-compliance-decoding-indias-medical-device-software-guidance-15623). A Software Bill of Materials (SBOM) is expected, and IEC 81001-5-1 and ISO/IEC 27001 are named — [Evysaif](https://evysaif.com/blog/cdsco-medical-device-software-guidance/).
- **[INTERPRETATION]** Open issues remain: cloud-based development and deployment, which updates need approval outside an ACP, and who counts as the "manufacturer" when development, hosting and marketing are split — [Cyril Amarchand, 29 Jan 2026](https://corporate.cyrilamarchandblogs.com/2026/01/medical-device-as-software-has-cdsco-guidance-changed-the-rules/).

### Inferences (mine, not from sources)
- **CT stroke screening:** this is image analysis to aid diagnosis, so it is in scope. Acute stroke is plausibly a "critical" situation:
  - A "detects or diagnoses stroke" claim points to **Class D**.
  - A triage or prioritisation claim ("drives clinical management") points to **Class C**.
  - Either way, licensing would sit with the Central Licensing Authority.
  - A research-grade classifier with no Indian validation could not lawfully be marketed for clinical use. Before a licence it can only run under a research or clinical-investigation set-up.
  - The pitch should say "research prototype, not for clinical decision-making".
- **Exercise recommendation and webcam scoring:**
  - If positioned as general fitness or education, it may be excluded.
  - Post-stroke rehab that quantifies movement for clinicians to adjust therapy is closer to "quantifying physiological parameters for clinical decisions". That would likely make it Class A or B ("informs" or "drives" management, non-serious).
  - The wording of the claim decides this.
- **LLM assistant:**
  - Patient education from cited documents is arguably excluded ("education").
  - Patient-specific treatment advice could bring it into scope.
  - CDSCO explicitly names hallucination risk.
- **PostgreSQL storage alone:** this is an excluded function (storage or archival).
- **Expected hospital asks:** a regulatory-status statement per module, an intended-use statement, a risk class rationale, a QMS plan (ISO 13485 and IEC 62304 are the usual expectations), an SBOM, and a plan for Indian clinical validation.

### Gaps
- I could not read the final CDSCO PDF (scanned image). The classification matrix, form numbers and 15-day timelines come from one consultancy blog (Evysaif) and are **unverified against the primary text**. Check the matrix against the PDF before quoting it in the pitch.
- No source found giving CDSCO review timelines for MD-27 or class C/D licences. I also found no CDSCO-specific example of stroke CT AI, rehab or exercise-monitoring software, or LLMs.
- I did not confirm whether the guidance names ISO 13485, IEC 62304 or ISO 14971.

---

## 2. DPDP Act 2023 and DPDP Rules 2025

### Takeaway
**[LAW]** The DPDP Rules 2025 were notified on 13/14 November 2025 and phase in over 18 months:
- 14 Nov 2025: the Data Protection Board.
- 14 Nov 2026: consent-manager registration, which is already in force at the date of this research.
- **14 May 2027**: substantive obligations (notice, consent, security, breach reporting, rights, SDF duties, cross-border, and the repeal of IT Act s.43A).

A hospital will expect a vendor to show readiness for May 2027 now.

### Cited Findings
- **[LAW]** The Gazette notifications are dated 13 November 2025, and the PIB release is dated 14 November 2025. Sources disagree on the G.S.R. number (843(E) vs 846(E)) — [search summary incl. Wikipedia, EY, Storyboard18](https://en.wikipedia.org/wiki/Digital_Personal_Data_Protection_Rules,_2025); [EY](https://www.ey.com/en_in/insights/cybersecurity/transforming-data-privacy-digital-personal-data-protection-rules-2025).
- **[LAW]** Phasing, per [Shardul Amarchand Mangaldas, 21 Nov 2025](https://www.amsshardul.com/insight/enforcement-of-the-dpdp-act-and-notification-of-the-dpdp-rules/):
  - **14 Nov 2025:** commencement, establishment of the Data Protection Board, and RTI/TRAI amendments.
  - **14 Nov 2026:** consent-manager registration and Board powers over consent managers.
  - **14 May 2027:** notice and consent, breach reporting, reasonable security safeguards, verifiable consent for children and persons with disabilities, SDF obligations, data principal rights, cross-border transfer, Board functions, and repeal of s.43A of the IT Act.
- **[LAW]** Breach reporting has two tiers to the Board, and every affected data principal must be told "regardless of the impact or materiality" — [Shardul Amarchand, 21 Nov 2025](https://www.amsshardul.com/insight/enforcement-of-the-dpdp-act-and-notification-of-the-dpdp-rules/). The detailed report (facts, impact, mitigation, cause) is due to the Board **within 72 hours** of awareness unless the Board extends the time. The initial intimation is "without delay" — [Scrut](https://www.scrut.io/post/dpdp-rules); [Glocert](https://www.glocertinternational.com/resources/guides/dpdp-rules-2025-compliance-timeline/) (vendor guides).
- **[LAW]** All data fiduciaries must retain personal data, traffic data and processing logs for **at least one year** for Seventh Schedule purposes. Grievances must be resolved within **90 days** at most — [Shardul Amarchand, 21 Nov 2025](https://www.amsshardul.com/insight/enforcement-of-the-dpdp-act-and-notification-of-the-dpdp-rules/).
- **[LAW]** Children's data needs verifiable parental consent, and some classes of fiduciaries and purposes are exempt — [Shardul Amarchand](https://www.amsshardul.com/insight/enforcement-of-the-dpdp-act-and-notification-of-the-dpdp-rules/).
- **[LAW]** SDFs must:
  - ensure that personal data identified by the Central Government (on a committee's recommendation) is not transferred outside India;
  - do due diligence that technical measures, **including algorithmic software**, do not risk data principals' rights.

  Source: [Shardul Amarchand](https://www.amsshardul.com/insight/enforcement-of-the-dpdp-act-and-notification-of-the-dpdp-rules/).
- **[LAW]** Section 16 is a negative-list model: transfers are allowed except to countries the Government restricts. Section 16(2) preserves stricter sectoral laws — [dpdpa.dcomply.in](https://dpdpa.dcomply.in/section-16-cross-border/); [ComplyDP](https://www.complydp.com/articles/dpdp-myth-cross-border-transfers-banned).
- **[INTERPRETATION]** As of mid-2026, no restricted-country list had been notified — [search summary of vendor commentary](https://www.complydp.com/articles/dpdp-transfer-restriction-authority-guide-202611). Using a foreign cloud region is still a "transfer outside India" — [same commentary set](https://dpdpa.support/articles/transfer-personal-data-outside-india/).
- **[LAW, per FAQ source]** Failure to notify a breach carries a penalty of up to ₹200 crore under the Schedule — [AMLegals DPDPA FAQ](https://amlegalsdpdpa.com/dpdpa-strategy/dpdpa-faq).

### Inferences
- In a hospital deployment the **hospital is usually the data fiduciary** and NeuroSense is the **data processor**. The hospital will push DPDP duties onto the vendor by contract: security safeguards, breach notice to the hospital fast enough to meet its 72-hour Board deadline, deletion, and processing logs kept for 1 year.
- If NeuroSense serves patients directly (home rehab via webcam), it becomes a **data fiduciary** itself and needs its own notice, consent, rights handling and grievance officer.
- Health data in volume could lead the Government to designate a large hospital group as an SDF. That would bring algorithmic due diligence and possible localisation, which flow down to vendors.

### Gaps
- I did not read the Gazette text. The detailed contents of the notice (Rule 3), the security-safeguards rule (encryption, access control, logs) and the exact penalty table (I believe the maximum is ₹250 crore for security failure, but that is unverified here) were not confirmed from primary sources.
- I did not verify whether any health-data localisation or restricted-country notification has been issued by Dec 2026, or whether any SDF has been designated.
- I did not confirm any specific clinical-establishment or medical-treatment exemption under s.7 "legitimate uses" (medical emergency) as applied to the product.

---

## 3. ICMR ethics guidelines, ethics committee approval and CTRI

### Takeaway
**[GUIDANCE]** The ICMR "Ethical guidelines for application of AI in biomedical research and healthcare" (March 2023) are the reference a medical college ethics committee (IEC) will use to review an AI validation study. They cover principles, ethics review, governance and informed consent, including the patient's right to refuse AI. I found no source in this session on CTRI rules or the ICMR 2017 National Ethical Guidelines.

### Cited Findings
- **[GUIDANCE]** ICMR released the AI ethics guidelines in March 2023. ICMR calls them a "living document". They cover ethical principles, guiding principles for stakeholders, the ethics review process, AI governance and informed consent. They are addressed to developers, researchers, clinicians, ethics committees, institutions and sponsors — [ICMR page](https://www.icmr.gov.in/ethical-guidelines-for-application-of-artificial-intelligence-in-biomedical-research-and-healthcare); [ICMR guidelines index](https://www.icmr.gov.in/guidelines).
- **[INTERPRETATION]** The consent process must let patients refuse AI technology, and ethics review of medical AI should involve legal experts — [K&S Partners newsletter](https://ksandk.com/newsletter/icmr-releases-ethical-guidelines-for-ai-in-healthcare-and-biomedical-research/). [MediaNama summary, May 2023](https://www.medianama.com/2023/05/223-icmr-ai-guidelines-summary-key-ideas/) gives more detail.
- **[INTERPRETATION]** For an Indian perspective on AI in neurology, ethics and law, see [PMC12000087](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12000087/).

### Inferences
- A validation study of NeuroSense's CT classifier on hospital scans, or a webcam rehab pilot with patients, will need:
  - approval from the institution's ethics committee (IEC);
  - informed consent, including consent to AI use and data sharing, or a documented consent waiver for retrospective anonymised CT;
  - a data-sharing agreement.
- Under the CDSCO guidance, a prospective device study would also need CDSCO clinical-investigation permission (see Section 1).
- Indian-population validation is now explicitly expected by CDSCO (see Section 1), which strengthens the case for a local retrospective study.

### Gaps
- **ICMR National Ethical Guidelines 2017:** not searched in this session. From background knowledge, they govern IEC composition and review categories (exempt, expedited, full) and consent for biomedical research with human participants. This is unverified here.
- **CTRI registration:** no source found. From background knowledge, ICMR and journals expect prospective clinical studies to be registered on CTRI (ctri.nic.in) before the first participant is enrolled, and New Drugs and Clinical Trials Rules 2019 requires it for drug trials. This is unverified, and the position for device and diagnostic-accuracy studies was not confirmed.
- **IEC registration:** I did not confirm whether IECs must be registered with CDSCO or the Department of Health Research (DHR, Naitik portal).

---

## 4. ABDM, FHIR (NRCeS), DICOM/PACS and EHR Standards 2016

### Takeaway
To integrate with ABDM, a vendor:
1. registers on the NHA sandbox;
2. passes milestones M1 (ABHA), M2 (HIP, sharing records) and M3 (HIU, requesting records) on V3 APIs;
3. passes functional testing, a WASA security audit by an STQC- or CERT-In-empanelled agency (a "Safe-to-Host" certificate) and Health Tech Committee approval;
4. receives production credentials.

Health records must be FHIR R4 bundles that conform to the NRCeS ABDM implementation guide. ABHA coverage is about 95 crore IDs (July 2026, PIB).

### Cited Findings
- **[GUIDANCE]** The official sandbox documents the HIP and HIU builds and an "Integration and Exit process" — [ABDM sandbox guidelines PDF](https://abdm.gov.in:8081/uploads/sandbox_guidelines_b39bcce23e.pdf); [ABDM HIP/HIU guidelines PDF](https://abdm.gov.in:8081/uploads/HIP_HIU_Guidelines_f85df336ec.pdf); [ABDM Building Blocks v8.3](https://abdm.gov.in:8081/uploads/ABDM_Building_Blocks_v8_3_External_Version_eabbc5c0f3_4_a96f40c645.pdf). These were not read in full.
- **[GUIDANCE]** Records follow the NRCeS FHIR R4 Implementation Guide (nrces.in/ndhm/fhir/r4) and are checked with the FHIR validator — [search summary of sandbox docs](https://kiranma72.github.io/abdm-docs/1-basics/about_abdm_sandbox); [AMRIT ABDM FHIR developer intro](https://piramal-swasthya.gitbook.io/amrit/architecture/integrations/abdm-fhir-developer-intro). The HIP flow runs: fetch care contexts → convert to FHIR R4 bundles that conform to NRCeS profiles → encrypt the payload — [Dev.to, 2026](https://dev.to/mr_manushukla/abdm-hip-integration-in-2026-fhir-r4-abha-linking-and-nabh-6th-edition-readiness-50i4) (community source).
- **[GUIDANCE, per vendor blog dated 4 Dec 2026]** Exit steps, in order:
  1. Functional testing by an NHA-empanelled agency plus an NHA demo, expected within 7 working days of onboarding.
  2. A **WASA by an STQC- or CERT-In-empanelled agency**, ending in a Safe-to-Host certificate and a Vulnerability Closure Certificate. "WASA is a mandate for ABDM integration." A non-empanelled VAPT "won't get you through." Web, Android and iOS each need a separate audit.
  3. HTC approval through an Exit Form, with the WASA certificate, a signed undertaking (sent as hard copy to NHA) and GSTIN.
  4. Production client ID and secret.

  M1 must be built on V3 APIs. Facility (HFR) and professional (HPR) registration runs in parallel, and HPR verification takes up to 30 days — [Astra Security blog, 4 Dec 2026](https://www.getastra.com/blog/compliance/abdm-sandbox/).
- **[GUIDANCE]** ABDM integration is organised into milestones, each with functional test cases — [Nirmitee guide](https://nirmitee.io/blog/abdm-integration-milestones-m1-m2-m3-m4-multi-software-guide); [Astra ABDM checklist](https://www.getastra.com/blog/compliance/abdm-compliance-checklist/).
- **[FACT]** ABDM figures:
  - 94.87 crore ABHAs as of 20 July 2026 — [PIB press release](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2288848&reg=48&lang=2); [Official-press report](https://www.official-press.com/ayushman-bharat-digital-mission-achieves-milestone-with-94-87-crore-abha-ids/).
  - A secondary source reports 97.61 crore as of 17 Sep 2026 (not verified) — [Srishti IAS](https://srishtiias.com/ayushman-bharat-digital-mission-abdm-abha-health-id-2026/).
  - A vendor reports more than 100 crore linked health records in 2026 — [Kentron](https://kentrontechnologies.com/blog/abdm-100-crore-health-records-abha-2026-hospitals/).
- **[GUIDANCE]** The Health Claims Exchange (HCX) has its own participant onboarding policy — [HCX specs v0.8](https://github.com/hcx-project/hcx-specs/blob/v0.8/healthcare-operations-policies/participant-onboarding.md). Not read in detail.
- NHA publishes an open-source ABDM wrapper to speed up integration — [NHA-ABDM/ABDM-wrapper](https://github.com/NHA-ABDM/ABDM-wrapper).

### Inferences
- **Integration roles:**
  - NeuroSense would most naturally be an **HIU**: it pulls a stroke patient's discharge summary or imaging report with consent.
  - It would also be an **HIP**, if it generates rehab progress records to share back.
  - A hospital will also accept integration through its existing HIS/EHR, which is often simpler: the HIS is already ABDM-certified and NeuroSense plugs into the HIS via FHIR or HL7.
- **Imaging:** an imaging-AI vendor will be expected to accept DICOM (not PNG slices) from PACS. That means a DICOM node (C-STORE/C-FIND or DICOMweb) and returning results as DICOM SR/SEG or HL7/FHIR DiagnosticReport. NeuroSense currently takes image slices, which is a gap the hospital IT team will raise.
- **Budget:** a WASA by an empanelled auditor is a gating cost for ABDM go-live.

### Gaps
- **MoHFW EHR Standards 2016:** no source found in this session. From background knowledge, they recommend SNOMED CT, LOINC, DICOM, HL7 and ISO/openEHR standards, and are non-binding guidelines. Unverified.
- **NABH 6th edition digital-health requirements:** not verified (mentioned only in a Dev.to title).
- **HCX:** I did not confirm the current operational status or certification steps.
- **ABDM sandbox:** I did not read the official exit-process page directly. The sequence comes from a vendor blog.

---

## 5. Security expectations: CERT-In, VAPT, ISO 27001/SOC 2, localisation, DISHA

### Takeaway
**[LAW]** The CERT-In Directions of 28 April 2022 (in force 27 June 2022) apply to every "body corporate", including a health-tech startup and a hospital. They require:
- reporting of listed incidents **within 6 hours**;
- **180-day** log retention (sources say in India);
- clock synchronisation with NIC/NPL;
- a named point of contact.

ABDM go-live needs a WASA by an empanelled auditor. The CDSCO guidance names ISO/IEC 27001 and IEC 81001-5-1. **[INTERPRETATION]** No law mandates ISO 27001 or SOC 2 for vendors; hospital procurement typically asks for them. DISHA status was not verified.

### Cited Findings
- **[LAW]** The CERT-In Directions of 28 April 2022, effective 27 June 2022, cover service providers, intermediaries, data centres, body corporates and Government organisations. They require reporting of the listed incident categories within 6 hours of noticing them — [Bitscore](https://www.bitscore.in/resources/cert-in-directions-six-hour-incident-reporting); [Ahuva](https://www.ahuva.in/resources/cert-in-directions-2022-incident-reporting-log-retention/); [Wikipedia: CERT-In](https://en.wikipedia.org/wiki/Indian_Computer_Emergency_Response_Team).
- **[LAW]** Logs of all ICT systems must be kept for a rolling 180 days, and clocks synced to NIC/NPL NTP — [Bitsandbyte](https://www.bitsandbyte.net/learn/cert-in-log-retention-and-time-sync); [Atrity](https://www.atrity.com/cert-in-incident-reporting-6-hour-rule-and-log-retention-best-practices/).
- **Conflict:** most sources say logs must be kept within India. One vendor cites the CERT-In FAQ as allowing storage abroad if the logs can be produced promptly. Verify against the CERT-In FAQ — [same sources as above](https://www.tcsa.in/frameworks/iso-27001/for-cert-in).
- **[INTERPRETATION]** The CERT-In directions do not mandate any certification — [search summary of vendor commentary](https://cybersigmacs.com/blog/cert-in-compliance-audit/).
- **[GUIDANCE]** The ABDM WASA must be done by an STQC- or CERT-In-empanelled agency — [Astra, 4 Dec 2026](https://www.getastra.com/blog/compliance/abdm-sandbox/).
- **[GUIDANCE]** The CDSCO MDSW guidance expects SBOM maintenance and lifecycle vulnerability handling, naming IEC 81001-5-1 and ISO/IEC 27001 — [Evysaif](https://evysaif.com/blog/cdsco-medical-device-software-guidance/).
- **[LAW]** From 14 May 2027, the DPDP "reasonable security safeguards" duty applies and IT Act s.43A is repealed — [Shardul Amarchand](https://www.amsshardul.com/insight/enforcement-of-the-dpdp-act-and-notification-of-the-dpdp-rules/).

### Inferences
- **Security pack for the hospital meeting:**
  - a CERT-In incident-response SOP with a 6-hour clock;
  - 180-day logs, kept in India;
  - NTP sync;
  - a VAPT/WASA report from a CERT-In empanelled auditor;
  - an ISO 27001 roadmap (SOC 2 matters less in India than with US customers);
  - encryption at rest and in transit for PostgreSQL;
  - role-based access and audit trails;
  - an SBOM;
  - a statement that webcam video is processed in the browser (MediaPipe) and not uploaded. This is a strong privacy point to emphasise, provided it is true in the build.
- **Hosting:** large hospitals and government bodies typically expect data hosted in India (an Indian cloud region or on-premise). For government work, a MeitY-empanelled cloud is typically expected. This is not verified in this session.

### Gaps
- **DISHA (Digital Information Security in Healthcare Act):** no source found. From background knowledge, it was a 2018 MoHFW draft that was never enacted and was effectively overtaken by the DPDP Act. This is unverified and should not be stated as fact without a source.
- I did not verify CERT-In's own FAQ text, the list of 20 incident types, or the MeitY cloud-empanelment requirement for government hospitals.

---

## 6. Using foreign LLM APIs (OpenAI) with patient data

### Takeaway
**[LAW]** The DPDP Act does not prohibit sending personal data abroad (s.16 negative list; no list notified as of mid-2026 per commentary). However, it counts as a cross-border transfer, the fiduciary remains accountable, and sectoral rules or SDF localisation can override it. **[INTERPRETATION]** Institutions will usually refuse identifiable patient data going to the public OpenAI API. Expected mitigations are de-identification before the call, an Indian-region deployment, or an on-premise or self-hosted open model.

### Cited Findings
- **[LAW]** s.16 allows transfers except to notified restricted countries. s.16(2) preserves stricter laws — [dpdpa.dcomply.in](https://dpdpa.dcomply.in/section-16-cross-border/); [dpdpactindia.in](https://dpdpactindia.in/dpdp-act/section-16/).
- **[INTERPRETATION]** Processing in a foreign region of the same cloud provider is still a transfer, and the fiduciary stays responsible under s.8 when a processor holds data overseas — [dpdpa.support](https://dpdpa.support/articles/transfer-personal-data-outside-india/); [Digio](https://www.digio.in/blog/cross-border-data-transfers-after-dpdp-a-practical-guide-2/).
- **[LAW]** SDFs can be required to keep government-identified data categories in India — [Shardul Amarchand, 21 Nov 2025](https://www.amsshardul.com/insight/enforcement-of-the-dpdp-act-and-notification-of-the-dpdp-rules/). One commentary lists health data as a likely category, but notification is not confirmed — [search summary](https://www.complydp.com/articles/dpdp-transfer-restriction-authority-guide-202611).
- **[GUIDANCE]** CDSCO names hallucination as an AI risk, and the ICMR AI guidelines require consent that allows refusal of AI — see Sections 1 and 3.

### Inferences
- **Current design:** the RAG assistant answers rehab questions from cited documents. If prompts carry no patient identifiers, the DPDP exposure is small. Say so explicitly, and show PII scrubbing before the API call.
- **Options to offer:**
  - (a) Keep the OpenAI API for non-identifiable education Q&A only.
  - (b) Use Azure OpenAI in an Indian region with a data-processing agreement.
  - (c) Self-host an open-weights model on the hospital's servers for anything touching records.
- **Model availability:** the current model (memory notes say gpt-6-luna) may not be available in Azure India regions. This must be checked.

### Gaps
- I did not confirm which Azure OpenAI models and regions (Central India, South India) are available in Dec 2026, or OpenAI's own data-residency offering for India.
- I found no Indian regulator or hospital policy that specifically bans foreign LLM APIs. Institutional refusal is my inference, not a sourced fact.

---

## Pitch-ready checklist (synthesis; each item traces to the sections above)

1. **Regulatory status per module:**
   - CT stroke screening: research use only, likely Class C/D under the CDSCO MDSW Guidance (21 Jul 2026).
   - Rehab scoring: Class A/B, or excluded as wellness, depending on the claim.
   - LLM: education only.
   - Storage: excluded.
2. **Regulatory path:** classification request on MD Online, then a QMS (ISO 13485/IEC 62304, to be verified), an ACP for model updates, an SBOM, and validation on Indian data.
3. **Clinical validation:** IEC approval under ICMR AI 2023 (and 2017 NEG) guidelines, consent that allows refusal of AI, and CTRI registration for prospective studies (to be verified). Add CDSCO clinical-investigation permission if needed.
4. **DPDP:** processor agreement with the hospital, breach notice to the hospital well inside 72 hours, 1-year processing logs, deletion on request, and readiness by **14 May 2027**.
5. **Security:**
   - CERT-In 6-hour incident SOP, 180-day logs in India, NTP sync;
   - VAPT/WASA by a CERT-In/STQC empanelled auditor;
   - ISO 27001 roadmap;
   - encryption and RBAC;
   - webcam data kept on the device.
6. **Integration:** a DICOM/PACS input path, FHIR R4 (NRCeS profiles) outputs, an ABDM HIU/HIP plan (sandbox → M1-M3 on V3 → WASA → HTC), or integration via the hospital's ABDM-certified HIS.
7. **LLM:** no identifiable data to the foreign API, with options for an Indian-region or on-premise model.
8. **Language to avoid:** do not claim "approved" or "clinically validated". This matches the repo's own statement that it is not validated, and the unverified "clinically approved" claim noted in the user's memory.
