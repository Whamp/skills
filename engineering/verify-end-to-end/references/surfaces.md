# Driving each surface

Pick the recipe for the surface each journey touches. A change can touch several; drive each one where its user meets it.

## Web interface

Use a headless browser that the repository already depends on, such as Playwright. Otherwise use any scriptable browser with an isolated profile.

- Find elements by role, label, and visible text. Use a test identifier only where the interface offers nothing a user would recognize.
- Wait for a visible outcome, a URL change, or a specific response. Fixed sleeps hide timing bugs and slow every run.
- Capture a screenshot before and after the decisive action, the browser console, and failed network requests. Keep a trace or video for multi-step flows.
- Sign in through the real sign-in page once, save the session state outside the evidence directory, and reuse it for later journeys, unless sign-in is the journey.

## Command line and terminal interfaces

Run each journey in a fresh pseudo-terminal or terminal multiplexer session with its own working directory and home directory.

- Send keystrokes as a user would, and wait for the prompt or output text rather than a timer.
- Capture the full transcript and the exit code. Check the files and other state the command claims to change.

## HTTP and other APIs

Call the API the way its documented client does, with the same authentication and content type.

- Save the request and response, including status and relevant headers, with tokens and cookies redacted.
- Confirm persisted effects with a second, independent read, such as a later request or a read-only database query.

## Background jobs, email, and webhooks

Trigger the job through the user action that causes it in production. Then poll its observable result with a timeout.

- Catch outgoing email with a local mail catcher and check the message a recipient would get.
- Receive outgoing webhooks with a local listener and save each payload.
- For incoming webhooks from a third party, use the provider's sandbox or replay a recorded payload, and record the realism lost.

## Desktop and mobile applications

Use the platform's automation layer: the accessibility tree on desktop, or a simulator or emulator driver on mobile. Capture screenshots and, for motion, a screen recording. When the platform cannot run on this machine, mark the journey blocked and name the machine it needs.
