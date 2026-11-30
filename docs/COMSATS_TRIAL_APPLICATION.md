# Application: supervised trial of Nigraan on COMSATS CCTV

> Items in [brackets] are for the team to fill in before submission.

**Date:** [date]
**To:** [The Director / Competent Authority], [Security Office / IT Services], COMSATS University Islamabad, [Campus]
**Through:** [Supervisor name, designation], Department of [Computer Science / Data Science]

**Subject: Request for permission to conduct a supervised, read-only trial of our Final Year Project "Nigraan" on COMSATS CCTV cameras**

Respected Sir/Madam,

We are final-year students of BS Data Science: [names and registration numbers], supervised by [supervisor]. We respectfully request permission to test our project, Nigraan, on a small number of campus CCTV cameras, on the terms below. An abstract of the project is attached.

## 1. Why this system is needed

- **Screens outnumber operators.** A control room usually has many cameras and few people. Attention drops over a long shift, so serious incidents are often noticed late, or only when the footage is reviewed afterwards.
- **Response time matters.** In a fight or a robbery, the first minutes decide the outcome. A prioritised alert that points the operator to the right camera shortens the time between the incident and a guard's arrival.
- **A human stays in control.** Nigraan only suggests. The operator verifies every alert, and nothing is dispatched automatically.
- **It is affordable.** It runs on an ordinary computer in the CCTV room, with no GPU server or cloud subscription, which suits institutions that cannot afford specialised hardware.
- **It respects privacy by design.** Processing happens on site, faces are blurred wherever a stored picture is shown, and no face recognition is used.

## 2. Why we need real cameras

The system has been tested only on public datasets and recorded clips. Real cameras differ in resolution, lighting, angle and frame rate, and a result on a public dataset says little about them. An honest evaluation needs real conditions. It would show how many incidents are missed, how many false alarms occur, and what camera quality the system needs. We will report the figures as they are, including weak results.

## 3. How we will test

**Part A: staged scenarios (footage kept).**
- Scenarios such as a scuffle, a snatching or a person running away are **acted out by our own team members**, each of whom has given written consent (form attached as Annex A).
- They happen at times and places you approve, and we inform the Security Office in advance so that staff do not respond to them as real emergencies.
- Everything is choreographed and safe. No real violence, and no weapons or weapon-like objects. A supervisor is present throughout.
- Footage of these sessions may be saved for evaluation, as set out in Section 4.

**Part B: ordinary footage (nothing kept).**
- The system watches the cameras' ordinary live footage so that we can count false alarms per camera per shift.
- During this part **nothing is stored**. Video is analysed in memory and discarded. We keep only anonymous counts.

## 4. Our commitments on data

1. **Passers-by are never recorded.** Outside the scheduled staged sessions, no footage, image or clip is saved, copied, exported or uploaded.
2. **Staged sessions only.** Saved footage is limited to the scheduled sessions and shows our consenting team members. Any saved clip in which another person appears is reviewed and deleted.
3. **Participants control their footage.** It is stored only on the team's own computer, used only for this project's evaluation, and deleted when the evaluation is complete. We will share it only if the participants consent in writing.
4. **No identification of people.** We use no face recognition, and we record no names or number plates. Following a person from camera to camera is tested only on consenting team members, and is switched off otherwise.
5. **No external transfer.** The trial computer needs no internet connection during the test, and no data leaves it.
6. **Read-only access.** We take only the video streams. We will not change, control or log in to any part of the university's camera system.
7. **Supervised access.** Only the named team members operate the system, supervised by [staff member / security officer] where you require it.
8. **Stop at any time.** We will stop on request, follow university IT and security policy, and sign any non-disclosure agreement you require.
9. **Clean-up.** At the end of the trial we will clear the computer of everything except the consented staged footage, and give you written confirmation.
10. **Results first.** We will share our findings with you before using them in any report, and camera locations will be anonymised.

## 5. What we request

- Read-only access to the streams of **[2 to 4]** cameras chosen by your office, in public areas such as [gates / corridors / parking].
- A trial period of **[number] days**, with staged sessions of about [duration] on [dates and times].
- Connection of **one standalone computer of ours** on the network segment you designate. We will install nothing on university systems.

## 6. Benefit to COMSATS

The university receives, at no cost, an independent assessment of its camera coverage and image quality for automated monitoring, and a locally built, privacy-conscious tool that could support campus safety in future.

We would be grateful for a meeting to explain the system and agree on the arrangements. Thank you for considering our request.

Yours sincerely,

[Names, registration numbers, contact details]

Supervisor: [name, signature, date]

---

## Annex A: Participant consent form

**Project:** Nigraan, a Final Year Project at COMSATS University Islamabad

I, [name], [registration number], agree to take part in staged test scenarios (such as a mock scuffle or snatching) that will be recorded by [campus] CCTV cameras for the evaluation of this project.

- I understand that the scenarios are choreographed, safe and supervised, and that I can stop at any time.
- I understand that the recordings show me, are stored only on the project team's computer, are used only for evaluating the system, and are deleted when the evaluation is complete.
- I understand that nobody else's footage is kept, and that my recordings will not be shared with anyone outside the project team and supervisor unless I agree in writing.
- I can withdraw my consent at any time, and my recordings will then be deleted.

Signature: ____________________  Date: ____________
