# Axion privacy design

Axion's default design keeps model inference on the user's device. The local model runtime receives the prompt and tool results over a loopback connection or in-process model call. The application must not silently route prompts to a hosted model.

## Expected network activity

- Initial installation may download the Axion adapter and base model from Hugging Face. This sends a model download request, not user prompts or workspace files.
- The web-search tool asks first. If accepted, only the search query is sent to DuckDuckGo. The user should remove secrets and private details before approving.
- `deep_research` asks separately before the search query and each selected HTTPS page request. It reads at most four distinct HTTPS results and passes bounded page excerpts and exact source URLs to the local model. Declined requests are skipped; private workspace files are not included in these requests.
- The page-reading tool asks first and shows the exact HTTPS URL. It connects only to a public IP address checked for that request, limits response size, and does not follow redirects automatically. The fetched page text is returned to the local model as untrusted input.
- Browser and connected-service actions will contact the websites/services the user chooses. Before sending a message, submitting a form, or sharing a file, the UI must show the destination and content and require confirmation.
- The runtime must not add analytics, remote crash reporting, prompt logging to a hosted service, or cloud-model fallback by default.

## Local data

The CLI and optional loopback web chat read and write files only from the configured Axion workspace. The web chat binds to `127.0.0.1`, checks the request origin and a per-process token for state-changing requests, and does not enable cross-origin access. It asks first and displays complete edits. Conversation history stays in memory for the current process. Persistent run traces are off by default; when `AXION_SAVE_RUNS=1`, prompts, model replies, and tool inputs/results are stored as inspectable local JSONL files under `axion_runs/` and can be deleted by the user. Approved Python runs in a disposable Docker container with no network and no host paths mounted; up to five selected text workspace files are copied into the container after the user reviews the code and a manifest with each file's path, size, and SHA-256 hash.

## Security boundary

Prompt injection in webpages or files is treated as untrusted content. Tool permissions are enforced by code rather than model instructions. Host-shell execution, browser actions, messaging, and other consequential operations remain disabled until their own isolated execution paths and explicit approval flows are implemented.
