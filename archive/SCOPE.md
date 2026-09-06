# Nigraan — Project Scope Document

> ## ⛔ SUPERSEDED — DO NOT USE AS A SOURCE OF TRUTH
>
> This is SCOPE v1.0, kept only as a historical record.
> **The current document is `docs/SCOPE_v2.md` — always read the version in the repository.**
>
> Scope was re-derived after the evaluation remarks: Intrusion became a deterministic rule rather than a learned class, and the success criteria were made measurable.
>
> Nothing in `archive/` is maintained. Where it disagrees with `docs/`,
> `docs/` is correct and this file is simply out of date. See the root
> `README.md` for the current document chain.

**Project Title:** Nigraan — AI-Assisted Surveillance System for Crime Detection and Decision Support
**Institution:** COMSATS University Islamabad (CUI), Islamabad Campus
**Programme:** Bachelor of Science in Data Science (2023–2027)
**Document Version:** 1.0
**Project Category:** C — Problem Solving and Artificial Intelligence (with elements of B — Web Application and H — Image Processing)

## Team

| Name | Registration No. |
|---|---|
| Muhammad Hashir | CIIT/SP23-BDS-034/ISB |
| Sarwat Irum Irfani | CIIT/SP23-BDS-046/ISB |
| Ali Ahmad | CIIT/SP23-BDS-006/ISB |

**Supervisor:** Dr. Nusrat Shaheen
**Project Sponsor:** COMSATS University Islamabad, Islamabad Campus
**Final Year Project Committee:** Project evaluation

---

## 1. Abstract

The rapid increase in urban crime rates has led to the widespread deployment of CCTV surveillance systems across cities. While these systems generate massive volumes of video data, most of it remains underutilised due to the heavy reliance on human operators who suffer from fatigue, reduced attention span, and delayed response times. These challenges are intensified during night-time surveillance, where poor lighting significantly reduces visibility and detection accuracy.

**Nigraan** is an AI-Assisted Crime Detection and Decision Support System designed to address these limitations by transforming passive CCTV monitoring into an active, intelligent, and data-driven security solution. It uses advanced computer vision and deep learning to automatically detect crime-related incidents in real time — **Fighting, Robbery, Assault, Shooting, and Intrusion**.

To ensure operational efficiency on standard hardware, the system incorporates **frame skipping** and **resolution optimisation**. A dedicated **low-light enhancement module** improves detection performance under poor illumination. Unlike fully autonomous systems, Nigraan adopts a **controlled automation** approach via an **AI-assisted auto-triage** mechanism that prioritises alerts based on confidence levels while keeping humans in the loop for medium-confidence cases. Verified or high-priority incidents are immediately communicated to law enforcement through a dedicated **police dashboard**.

In addition to real-time alerting, the system aggregates verified incident data to generate analytical insights — crime hotspots, temporal trends, and experimental area-wise risk estimation — supporting strategic patrol planning.

---

## 2. Introduction

The rapid urbanisation of modern cities has resulted in extensive CCTV surveillance infrastructure aimed at enhancing public safety. Despite this growth, effectiveness remains limited due to dependence on manual monitoring. Operators are required to observe multiple feeds simultaneously for prolonged periods, leading to cognitive fatigue and missed events. Surveillance systems frequently function reactively — footage reviewed only after a crime has occurred.

A second major challenge is **reduced effectiveness during night-time operations**: poor lighting degrades video quality, making accurate detection difficult for both humans and automated systems. Fully automated systems lacking human oversight generate excessive **false alarms** triggered by non-threatening movements (shadows, animals, environmental changes), reducing trust and burdening security personnel.

Nigraan overcomes these challenges by introducing an intelligent AI-assisted surveillance platform enabling real-time crime detection, controlled automation, and data-driven decision support. By combining deep learning–based detection, low-light enhancement, and structured alert verification workflows, the system enhances situational awareness and facilitates faster, more informed responses by law enforcement agencies.

---

## 3. Problem Statement

With the exponential increase in surveillance cameras, continuous manual monitoring of feeds is impractical. Research indicates an operator's attention span significantly decreases after short periods of continuous observation, leading to delayed responses and missed incidents. Most surveillance systems primarily serve as **evidence collection tools rather than proactive crime-prevention mechanisms**.

In addition to human limitations, existing technological solutions face critical technical challenges:

- **Poor detection performance in low-light environments**, where many urban crimes occur. Standard cameras and AI models often fail to extract meaningful features.
- **High false-positive rates** in fully automated systems, causing alarm fatigue.
- **Lack of seamless integration** between surveillance control rooms and police dispatch units, resulting in delayed responses even when incidents are identified.

These challenges highlight the need for a system that balances intelligent automation with controlled human oversight while providing actionable insights rather than raw video data.

---

## 4. Problem Solution / Objectives of the Proposed System

Nigraan provides an AI-powered decision support platform that acts as an intelligent assistant for security operators and law enforcement. It continuously analyses live CCTV feeds to detect predefined crime incidents using deep learning. To maintain real-time performance on standard hardware, **frame skipping** is employed. A dedicated **low-light enhancement module** improves visibility and detection accuracy at night.

A key feature is the **AI-assisted auto-triage mechanism**:

- **High-confidence alerts** are automatically escalated.
- **Medium-confidence alerts** are sent for operator verification.
- **Low-confidence detections** are logged for analysis.

Verified or high-priority incidents trigger immediate alerts on a dedicated police dashboard with location data and visual evidence. Beyond real-time intervention, the system aggregates verified incident data to generate **crime heatmaps, temporal trends, and experimental risk estimation** for strategic, data-driven policing.

### 4.1 Business Objectives

| ID | Objective |
|---|---|
| **BO-1** | Develop a deep learning–based model capable of detecting multiple crime incidents (Fighting, Robbery, Assault, Shooting, Intrusion). |
| **BO-2** | Implement low-light image enhancement techniques to improve detection accuracy during night-time surveillance. |
| **BO-3** | Design and implement an AI-assisted auto-triage mechanism that prioritises detected incidents into high, medium, and low confidence categories. |
| **BO-4** | Develop a real-time alerting system that delivers verified or high-priority incidents to law enforcement dashboards with visual evidence and location information. |
| **BO-5** | Ensure real-time processing efficiency through frame skipping and resolution optimisation. |
| **BO-6** | Provide analytical dashboards visualising crime hotspots, temporal trends, performance metrics, and experimental area-wise risk estimation for decision support. |

---

## 5. Related System Analysis / Literature Review

Numerous Video Management Systems (VMS) and AI analytics tools exist in the market, yet they lack the specialised workflow required for seamless police integration. Most operate as **passive recording repositories** or expensive **post-incident investigation tools**, failing to provide real-time, active intervention. Standard computer vision models suffer significant performance degradation in poor lighting, rendering them ineffective at night when crime rates are highest.

### Table 1 — Related System Analysis with Proposed Project Solution

| Application Name | Weakness | Nigraan's Solution |
|---|---|---|
| **Milestone XProtect** | Primarily a video recording / monitoring system; relies heavily on human operators for continuous vigilance and incident detection. | Introduces AI-assisted crime gesture detection to automate monitoring and reduce operator fatigue. |
| **BriefCam** | Powerful video analytics platform but expensive; focuses largely on post-event analysis rather than immediate, real-time intervention. | Emphasises real-time alert generation with human-in-the-loop verification to support timely response workflows. |
| **Standard Motion Detection Systems** | Trigger alerts on any motion (animals, shadows, trees), causing frequent false alarms and alarm fatigue. | Uses behaviour-based gesture recognition to identify specific crime-related actions, significantly reducing false positives. |
| **Conventional CCTV Monitoring** | Requires continuous human attention; prone to missed incidents due to fatigue, especially at night. | Combines low-light image enhancement with AI-based detection to assist operators under challenging conditions. |

---

## 6. Vision Statement

Nigraan envisions a safer urban environment where artificial intelligence augments human decision-making in surveillance operations. The system aims to transform traditional CCTV monitoring from a passive, reactive process into an active, intelligent, and data-driven security mechanism. By reducing operator fatigue, improving detection accuracy, and providing actionable analytical insights, Nigraan seeks to enhance coordination between surveillance personnel and law enforcement agencies, contributing to faster response times and more effective crime-prevention strategies.

---

## 7. Scope

The scope of the Nigraan platform includes development of an AI-assisted crime detection and decision support system that integrates real-time CCTV surveillance with law enforcement response mechanisms. The system:

- Ingests live video streams from existing CCTV infrastructures using **RTSP**.
- Analyses streams using deep learning to detect predefined crime incidents — **Fighting, Robbery, Assault, Shooting, Intrusion**.
- Uses **frame skipping** and **resolution downscaling** to ensure real-time performance on standard hardware.
- Includes a **low-light enhancement module** for improved night-time detection.
- Provides an **AI-assisted auto-triage mechanism** prioritising incidents into high / medium / low confidence categories — controlled automation with human verification for medium-confidence cases.
- Communicates verified or high-priority incidents to law enforcement through a dedicated **police dashboard** with visual evidence and location details.
- Aggregates verified incident data to provide **crime heatmaps, temporal trend analysis, system performance evaluation, and experimental area-wise risk estimation**.

The system is developed as a **functional prototype** intended to demonstrate the practical application of data science and AI in real-world crime surveillance. **It does not aim to replace human judgment.**

---

## 8. Modules

### 7.1.1 Module 1 — User Authentication (Security & Police)
- **FE-1:** Secure login for Surveillance Operators and Police/Admin users.
- **FE-2:** Role-based access control: operators verify alerts; police users access alerts and analytics.
- **FE-3:** Logging of user actions for accountability and audit trails.

### 7.1.2 Module 2 — Video Ingestion and Stream Management
- **FE-1:** Connection to multiple RTSP-based CCTV camera streams.
- **FE-2:** Camera metadata management (location, identifiers).
- **FE-3:** Stream availability and basic health monitoring.

### 7.1.3 Module 3 — Preprocessing and Low-Light Enhancement
- **FE-1:** Automatic detection of low-brightness frames.
- **FE-2:** Enhancement via gamma correction and histogram equalisation.
- **FE-3:** Forwarding enhanced frames to the detection engine.

### 7.1.4 Module 4 — AI-Based Detection & Optimisation Engine
- **FE-1:** Real-time classification: Fighting, Robbery, Assault, Shooting, Intrusion.
- **FE-2:** Frame skipping and resolution downscaling integration.
- **FE-3:** Lightweight "Gatekeeper" motion-detection layer that triggers the resource-heavy action recognition model.
- **FE-4:** Candidate alerts when confidence thresholds are exceeded.

### 7.1.5 Module 5 — AI-Assisted Auto-Triage Agent
- **FE-1:** Categorisation into **High (Critical)**, **Medium (Review)**, and **Low (Log-only)** priority queues.
- **FE-2:** High-confidence alerts (≥ 90%) immediately pushed to top of Operator's Active Queue with visual urgency indicators (pop-ups / red borders).
- **FE-3:** Mandates operator confirmation for high-risk alerts before forwarding to the Police Dashboard, preventing false positives (e.g., friends joking vs. fighting).
- **FE-4:** Automatic logging of low-confidence detections without interrupting the operator workflow.

### 7.1.6 Module 6 — Operator Surveillance Dashboard
- **FE-1:** Grid-based display of live camera feeds.
- **FE-2:** Visual highlighting of feeds with detected incidents.
- **FE-3:** Operator interface to verify or dismiss alerts.
- **FE-4:** Display of key frames and incident details for decision-making.

### 7.1.7 Module 7 — Evidence Capture and Storage
- **FE-1:** Automatic snapshot saving for detected incidents.
- **FE-2:** Storage of short video clips for verified or high-priority incidents.
- **FE-3:** Linking of evidence files with incident records.

### 7.1.8 Module 8 — Enhanced Notification & Dispatch System
- **FE-1:** Critical alerts sent to police via SMS and Email.
- **FE-2:** Alerts synchronised across Mobile App, Desktop, and Control Room interfaces.

### 7.1.9 Module 9 — Incident Reporting and Database Management
- **FE-1:** Storage of incident metadata (time, location, type, confidence).
- **FE-2:** Incident lifecycle states (Pending, Dispatched, Resolved).
- **FE-3:** Querying and historical analysis support.

### 7.1.10 Module 10 — Police Command Dashboard
- **FE-1:** Map-based visualisation of incident locations with real-time audible / visual indicators.
- **FE-2:** Access to visual evidence for rapid field response.
- **FE-3:** Access to incident details.
- **FE-4:** Ability to update incident response status.

### 7.1.11 Module 11 — Crime Trends Visualisation and Reporting
- **FE-1:** Crime heatmaps based on verified incidents.
- **FE-2:** Time-based trend analysis by hour, day, crime type.
- **FE-3:** Filtering and reporting capabilities for decision support.

### 7.1.12 Module 12 — Evaluation Matrix & Risk Estimation
- **FE-1:** Detailed analysis of Precision, Recall, and F1-Scores for model reliability validation.
- **FE-2:** Comparison of AI-assisted vs. manual human-verified outcomes to quantify efficiency gains.
- **FE-3:** Experimental area-wise risk estimation based on verified historical data.

---

## 9. System Limitations / Constraints

| ID | Limitation |
|---|---|
| **LI-1** | Reduced detection accuracy when critical actions are partially or fully **occluded** by large obstacles (vehicles, walls, trees, dense crowds). |
| **LI-2** | Despite low-light enhancement, performance is limited in **extreme low-light or zero-light** conditions, particularly without IR camera support. |
| **LI-3** | Footage from **very low-resolution or outdated analogue cameras** may not provide sufficient spatial/temporal detail for accurate classification. |
| **LI-4** | **Network latency, packet loss, or heavy traffic** may introduce minor delays — frame skipping and processing optimisations minimise but cannot fully eliminate lag. |

---

## 10. Data Gathering Approach

The project will use comprehensive datasets to ensure model robustness:

- **Primary training data:** **UCF-Crime Dataset** — real-world surveillance videos.
- **Night-time augmentation:** **ExDark (Exclusively Dark Image) Dataset** combined with **synthetic low-light augmentation** applied to standard videos.

This ensures the model learns to recognise gestures even in poor lighting conditions.

---

## 11. Tools and Technologies

### 11.1 Development & Design Tools

| Tool | Version | Rationale |
|---|---|---|
| MS Visual Studio | 1.84 | IDE |
| Draw.io | 1.26.14 | Use Case Design |
| MS Word | 365 | Documentation |
| MS PowerPoint | 365 | Presentation |
| Visual Paradigm | 10.0 | UML Modelling |
| Figma | Latest | Mockup and UI design |
| MongoDB | Latest | Database for storing crime logs and metadata |

### 11.2 Implementation Stack

| Technology | Version | Rationale |
|---|---|---|
| Python | 3.10+ | Core language for AI/ML development |
| TensorFlow / PyTorch | Latest | Deep learning frameworks for training the gesture detection model |
| YOLO / LSTM / LRCN | v8 / Custom | Object detection and temporal action recognition |
| React.js | 18.x | Frontend for Operator and Police Dashboards |
| WebSockets (Socket.io) | Latest | Real-time alerts between Operator and Police dashboards |
| FastAPI / Flask | Latest | Backend API connecting AI engine with web interface |
| OpenCV | 4.x | Image processing, video stream handling, low-light enhancement |

---

## 12. Project Stakeholders and Roles

| Role | Stakeholder |
|---|---|
| **Project Sponsor** | COMSATS University Islamabad, Islamabad Campus |
| **Project Team** | Sarwat Irum Irfani · Muhammad Hashir · Ali Ahmad |
| **Project Supervisor** | Dr. Nusrat Shaheen |
| **Final Year Project Committee** | Project evaluation |

---

## 13. Module-Based Work Division

| Student Name | Reg. No. | Modules |
|---|---|---|
| Muhammad Hashir | SP23-BDS-034 | Module 1, Module 4, Module 8, Module 12 |
| Sarwat Irum Irfani | SP23-BDS-046 | Module 2, Module 5, Module 9, Module 11 |
| Ali Ahmad | SP23-BDS-006 | Module 3, Module 6, Module 7, Module 10 |

---

## 14. Work Breakdown Structure (WBS)

**Total Estimated Duration:** ~280 days across 5 phases.

### Phase 1 — Planning & Analysis (35 days)

| ID | Task | Assigned To | Days |
|---|---|---|---|
| 1.1 | Project Scope Analysis & Feasibility | All Members | 10 |
| 1.2 | Requirement Gathering (Stakeholder Meetings) | Hashir, Sarwat, Ali | 10 |
| 1.3 | Existing System Study & Environment Setup | Hashir, Ali | 10 |
| 1.4 | Finalising Project Plan & Work Division | All Members | 5 |

### Phase 2 — System Design (40 days)

| ID | Task | Assigned To | Days |
|---|---|---|---|
| 2.1 | System Architecture Design | Hashir, Ali | 10 |
| 2.2 | Database Schema & Data Model Design | Sarwat, Ali | 10 |
| 2.3 | UI/UX Wireframes (Operator & Police Dashboards) | Sarwat, Ali | 10 |
| 2.4 | AI Pipeline & Model Architecture Design | Hashir | 10 |

### Phase 3 — Development / Module Implementation (130 days)

#### 3.1 Core Systems & Ingestion
| ID | Module | Assigned To | Days |
|---|---|---|---|
| 3.1.1 | Module 1: User Authentication | Muhammad Hashir | 10 |
| 3.1.2 | Module 2: Video Ingestion & Stream Management | Sarwat Irum Irfani | 15 |
| 3.1.3 | Module 3: Preprocessing & Low-Light Enhancement | Ali Ahmad | 20 |

#### 3.2 AI Engine & Optimisation
| ID | Module | Assigned To | Days |
|---|---|---|---|
| 3.2.1 | Module 4: AI-Based Crime Detection Engine (Training) | Muhammad Hashir | 40 |
| 3.2.2 | Module 5: Real-Time Processing Optimisation | Sarwat Irum Irfani | 15 |
| 3.2.3 | Module 12: Model Evaluation & Risk Estimation | Muhammad Hashir | 15 |

#### 3.3 Logic & Triage
| ID | Module | Assigned To | Days |
|---|---|---|---|
| 3.3.1 | Module 6: AI-Assisted Auto-Triage Agent | Ali Ahmad | 20 |
| 3.3.2 | Module 9: Incident Reporting & Database Management | Sarwat Irum Irfani | 15 |

#### 3.4 Dashboards & Frontend
| ID | Module | Assigned To | Days |
|---|---|---|---|
| 3.4.1 | Module 7: Operator Surveillance Dashboard | Ali Ahmad | 20 |
| 3.4.2 | Module 10: Police Dispatch Dashboard | Ali Ahmad | 20 |
| 3.4.3 | Module 11: Crime Trends Visualisation & Reporting | Sarwat Irum Irfani | 15 |
| 3.4.4 | Module 8: Evidence Capture & Storage | Muhammad Hashir | 10 |

### Phase 4 — Testing & Integration (45 days)

| ID | Task | Assigned To | Days |
|---|---|---|---|
| 4.1 | Unit Testing (Individual Modules) | Individual Owners | 15 |
| 4.2 | System Integration (AI + DB + Dashboards) | All Members | 15 |
| 4.3 | Field Testing (Low Light & Real Streams) | Ali, Hashir | 10 |
| 4.4 | Security & Performance Hardening | Sarwat | 5 |

### Phase 5 — Deployment & Documentation (30 days)

| ID | Task | Assigned To | Days |
|---|---|---|---|
| 5.1 | Final Deployment (On-Site / Cloud) | Sarwat, Ali | 10 |
| 5.2 | User Manuals & Technical Documentation | Hashir | 10 |
| 5.3 | Final Presentation & Defense Prep | All Members | 10 |

---

## 15. Mockups

Mockups are referenced in the original document for the Operator Dashboard, Police Command Dashboard, and supporting screens. Detailed mockups (M1–M40) and their derived functional requirements are documented exhaustively in the SRS document.

---

## 16. References

1. VisionX — *AI in Security and Surveillance* — https://visionx.io/blog/ai-in-security-and-surveillance/
2. Qualys community resource.
3. Hampapur, A., et al. (2024, August 1). *Smart Surveillance: Applications, Technologies and Implications.*
4. Kahla, L. Z., & N. G. (2024, May 5). *Leveraging Artificial Intelligence for Crime Detection and Prevention.*

---

## 17. Plagiarism Report

To be attached as per university policy.
