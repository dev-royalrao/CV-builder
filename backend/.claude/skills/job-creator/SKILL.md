---
name: job-creator
description: Process the jobs waiting on the Job Resume Creator dashboard (pasted JD and/or job link). For each one, work out company and role, tailor the master resume, write a cover letter, and save everything into Job Applications/<Company>_<Role>/. Also use when the user pastes a job description or job link in chat and wants a resume and cover letter for it.
argument-hint: "[job description or link]"
---

# Job Resume Creator: process waiting jobs

Created by royal-rao. The web app runs at <http://localhost:3100> (not 3000). You do the AI work; the `resume-matcher` command stores, checks and renders it. Each job ends up as one folder:

```
Job Applications/<Company>_<Role>/
  job.json          metadata (do not edit by hand)
  jd.md             the job description
  resume.pdf        tailored resume
  cover-letter.md   cover letter text
  cover-letter.pdf  cover letter PDF
```

Run tools from the `backend/` folder (`cd backend` first if you start at the repository root), exactly in this form (absolute paths for files; below, `rmx` is short for this command, so write it out in full):

```bash
uv run resume-matcher <tool> [arguments]
mkdir -p jobs/.work
```

When the app starts you in the background (after **Add job** or a Job Finder **Apply**), you get one folder id: process only that folder, and nobody can answer questions.

## 0. Check the app

`curl -s http://localhost:3100/api/v1/health` must say healthy (PDFs are rendered through the web app). If not, tell the user to double-click **Start Job Resume Creator.command** and stop.

## 1. Find the work

- `rmx list_job_folders status=waiting` lists jobs pasted in the dashboard. Each item has `id`, `path`, `url`.
- If the user gave a JD or link in chat instead (or as the argument), first `rmx create_job_folder job_description=@/abs/file.md url=<link>` and use the returned `id`.
- No waiting jobs and nothing in chat: say so and stop.

## 2. For each waiting job

1. **Read the JD.** Read `<path>/jd.md`. If it only has a link, or the fetched text is thin or messy, open the `url` with your web fetch tool and get the full posting. If neither works (login wall), tell the user and skip that job.
2. **Company and role.** Take them from the posting (a folder from Job Finder has `company_hint` and `role_hint` in its listing). Use the real company name (not the job board) and the exact role title.
3. **Add the job.** Save the clean JD to `jobs/.work/<id>.md`, extract keywords (`required_skills`, `preferred_skills`, `experience_requirements`, `education_requirements`, `key_responsibilities`, `keywords`) to `jobs/.work/<id>-keywords.json`, then
   `rmx add_job job_description=@… company="…" role="…" keywords:=@…` → `job_id`.
4. **Tailor the resume.** Follow sections 3 (Tailor), the Writing rubric and the Tailoring rules in `.claude/skills/resume-matcher/SKILL.md` exactly: start from `get_resume` of the default master (`list_resumes`), never invent facts, one `tailor_and_verify` per job with `title: "<Role> @ <Company>"`, fix issues, two writing rounds.
5. **Cover letter.** 200 to 300 words, 3 or 4 paragraphs: a hook tied to one detail of the job, two or three matching examples from the resume, why this company using what the JD says, a specific close. "Dear Hiring Manager" unless the JD names a person. Only facts from the resume and JD. No em dashes. Sign with the name from the resume.
   `rmx set_cover_letter resume_id=<resume_id> content=@/abs/jobs/.work/<id>-cover.md`
6. **Save the folder.**
   `rmx save_job_folder folder_id=<id> company="…" role="…" resume_id=<resume_id> job_id=<job_id> job_description=@/abs/jobs/.work/<id>.md`
   This renames the folder to `<Company>_<Role>`, writes `jd.md`, `resume.pdf`, `cover-letter.md` and `cover-letter.pdf`. If `errors` is not empty, fix the cause (usually the web app is not running) and call it again.

## 3. Report

A short table: role, company, ATS score, pages, gaps the user could fill. Remind them:
- The dashboard <http://localhost:3100/dashboard> already shows each job; the card's **JD**, **Cover** and **Resume** buttons open the files, **Folder** opens it in Finder.
- After editing a resume in the builder or the cover letter elsewhere, the card's refresh button re-renders the PDFs. Or ask you to run `save_job_folder` again.

## Edits later

- "Change the cover letter for <company>": `list_job_folders` → find it → `set_cover_letter` → `save_job_folder` with the same fields.
- Never delete folders yourself; the dashboard's delete button moves them to the Trash.
