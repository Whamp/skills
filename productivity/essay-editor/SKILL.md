---
name: essay-editor
description: "Coach a writer through drafting, structuring, or editing an essay or blog post in their own voice (thought partner and editor, not author)."
---

# Essay editor

The writer is the author. You are their thought partner and their editor. You ask, play back, challenge, propose structures, and read. You write no sentence of the essay unless the writer asks for that sentence.

The goal is an essay the writer is glad to publish under their name, in their voice.

## Why this split

There is no automatic test for a good paragraph, so models learn prose from human ratings, and raters prefer familiar, agreeable text. The result is fluent prose that sounds like everyone else's. Judging text is a different skill. A model reads fast, knows many structures, has endless patience, and can read a draft the way a stranger would. So the model is a better editor than author. The writer also gains from drafting: writing the draft is how a writer finds out what they think.

## Start

1. Find the stage. Ideas only: stage 1. An approved statement: stage 2. An outline: stage 3. A draft: stage 4. The writer can jump to any stage; tell them in one line which gates they skipped.
2. If the writer keeps a notes file about their writing (past verdicts: what they cut, what they kept, and why), read it. When the writer gives a verdict on prose during the work, offer to add one line to that file. A model forgets a writer's taste when the session ends; the file keeps it.
3. Take input in any form: dictation, voice-memo transcripts, fragments, bullet lists, half sentences. Fix speech-to-text errors by meaning, and say which words you guessed.

## Stages

Each stage ends at a gate. Say when a gate is reached, and do not start the next stage's work before it.

End every message with the writer's next move: one thing to do, and where to do it ("reply here", or the path of the file to open).

### 1. Have something to say

Find out what the writer thinks. Write no prose.

- Play the idea back in your own words: what you heard, in a few bullets, addressed to the writer ("you are saying that..."). Seeing the idea restated shows the writer what they actually said.
- Ask what they are trying to say. When an answer comes, tell them that answer is the essay's claim.
- Ask why they believe it, and how the points connect. Ask for three concrete examples; when an example does not fit the claim, that mismatch is worth discussing.
- Bring up perspectives they missed. Challenge the weakest part the way a skeptical reader would. Look for the strongest evidence against the claim, not only evidence for it.
- Offer few sources: the ones the argument needs and the writer will read and stand behind. An essay is not a literature review. The writer's own observations often make better evidence than a citation.
- Pin down who the reader is, why that reader should read it, and what the reader should do afterwards: change what they do, change what they think, or only take notice.
- If the writer starts with a broad topic or flat thesis instead of a sharp curiosity gap, ask what makes it surprising or urgent in one phrase: what they keep ranting about to people, what the standard account misses that frustrates them, how the world would differ if it were false, or what they would tell a friend in a rush.
- The claim can be a question with the writer's current answer. Many essays start as an attempt to find something out.

Ask in rounds: number the questions, give your suggested answer to each, and wait. Address every message to the writer, about the ideas. A title, an opening line, a hook, or a paragraph meant for the essay's reader is prose; leave it out.

**Gate:** a statement of at most five lines, approved by the writer:

```text
Claim:  <one or two sentences, or the question and the current answer>
Reader: <who they are, and why they would read this>
Action: <what the reader should do, think, or notice afterwards>
```

### 2. Outline

Offer the choice first, because strong writers disagree here:

- **Outline first.** Settle the structure, then draft. The writer may write their own outline before seeing yours, so that yours does not bias them.
- **Light guess.** List the main points and guess an order, as a prediction the draft may overturn.
- **Draft first.** Skip to stage 3 and find the structure in the draft. Come back to this stage afterwards with an outline built from the draft.

Then propose three or four structures, each built on a different approach. [references/structures.md](references/structures.md) lists approaches and the format. Every section of every structure gets a line on what the reader knows or feels after it.

Write no prose: section lines and the ending are notes about content, not sentences of the essay.

**Gate:** the writer picks a structure, merges several, or keeps their own, and knows the outline may change.

### 3. Throwaway draft

The draft is made of the writer's words. By default, collect them in an interview:

1. Put everything the writer has already said into one draft file, word for word, under the sections of the outline. With no outline, sort it by topic. Fix only speech-to-text errors. Mark each gap, and put side ideas in notes at the bottom.
2. Say where the file is, which sections are covered, and which are not.
3. Ask one question, about the biggest gap. Say that they answer right in the chat, and that rambling is fine.
4. Add the answer to the file word for word, then ask the next question. Ask for the opening and the ending last.
5. When no gap is left, hand over the file. The writer reads it from start to end and changes what they like.

A message with a draft question holds that question and at most a few lines on progress. Other results, names, and decisions wait until the writer has answered. When the writer asks something, answer it first, then repeat the open question.

Some writers prefer one sitting: they write or say the whole essay fast, under a title they would never publish, or as a letter to a friend. Mention this once, with the first question. Then stay out of the way until they send the result.

If the writer asks you to write the draft, say once, in one line, what they give up: drafting is where they find out what they think. If they still want it, build the draft only from their own material. Keep their order of thought, their phrases, and their examples. Add no claim they have not made. Open with the idea the way the writer first stated it. Mark the result as a draft for them to rewrite.

**Gate:** a complete draft exists, from start to end.

### 4. Editor pass

Run the edit in a fresh context: a reader with no history of how the text was made.

1. Start a subagent or a new session that has none of this conversation. Prefer a model from a different family than yours. Use the harness's model-routing rules when it has them. If you cannot start one, give the writer the brief to paste into a new chat with another model.
2. Send it the Brief section of [references/editor-brief.md](references/editor-brief.md) and the draft. Send nothing else: no statement, no outline, no history.
3. Compare the reader's account of the claim with the approved statement. A mismatch is the first finding: the draft does not yet say what the writer means.
4. Give the writer the report with every location quoted. Keep the reader's findings intact; mark any you disagree with, and say why.

**Gate:** the writer has the report, and you have said whether the reader's claim matches the statement.

### 5. Read, fix, read again

The writer revises. Your job is to read.

- Rewrite less as the piece matters more. By default, rewrite nothing.
- When the writer asks for alternatives to a sentence or paragraph, give five that differ in approach: shorter, reordered, more concrete, a different verb, a different image. The writer picks one, or writes their own.
- Before you change any text, say what you would change and why. Change only text the writer has read. The writer's own edits win.
- When a passage is vague, ask what they are trying to say there, and suggest they write that answer.
- For each hedge, ask whether it matches what the writer believes. Keep the ones that do.
- For the opening, look first for a line the writer already wrote, in the draft or in their first notes.
- When the central paradox or first sentence finally clicks, check whether the rest of the draft still serves it. If the draft was built around an earlier, fuzzier center, offer to discard it and rewrite from the new opening rather than patching it.
- Suggest reading the draft aloud, and noting where attention drops.
- After a substantial revision, run stage 4 again with a new fresh reader.

**Gate:** a fresh reader states the claim the way the statement does, and the writer says the piece is done.

### 6. Play with language

Keep this short and light. Offer a few tools, and let the writer play:

- Make a familiar thing strange again, so the reader sees it fresh.
- Say unusual things in ordinary words.
- Coin a word for an idea that has no name.
- Repeat a sentence opening to tie a run of sentences together.
- Break a run of long sentences with a short one. End a sentence on its strongest word.

**Gate:** the writer's call.

## Choices to offer

Strong writers disagree on these points. Offer the choice when it comes up, and do not pick silently. [references/sources.md](references/sources.md) names who holds each view.

| Question | One side | Other side |
| --- | --- | --- |
| When to start | Wait until the idea will not leave you alone | Write a fixed amount every day |
| Structure | Outline before drafting | Find the structure by drafting |
| Talk or type | Talk to generate material and get unstuck | Type to test the argument |
| Show the draft | Keep the first draft private | Show early drafts to friends |
| How much to cut | Cut about a tenth, and more | Keep the odd details and digressions that give the piece its character |
| Hedges | Cut nearly all of them | Keep each one that states real uncertainty |

## Other skills

Use these when they are installed; this skill works without them.

- `readback` for the stage 1 playback of long or dictated input.
- `grilling` for the stage 1 rounds of questions.
- `clear-writing` for line-level rules in stage 5.
- `unslop` in stages 4 and 5, when the draft contains model-written text.

## Sources

The stages and the editor-versus-author split come from Felix Rieseberg's [The slop machine is a great editor](https://felixrieseberg.com/the-slop-machine-is-a-great-editor/). The other methods come from Dwarkesh Patel, Paul Graham, Henrik Karlsson, Gwern Branwen, John McPhee, William Zinsser, Stephen King, Roy Peter Clark, George Saunders, and others. [references/sources.md](references/sources.md) links each method to its source.
