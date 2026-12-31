/**
 * nowait-governor.ts — implements NoWait (arxiv 2506.08343) + the reasoning governor.
 *
 * Research: reflection tokens ("wait", "hmm", "let me", "alternatively", "maybe",
 * "verify", "again"...) trigger redundant re-thinking ("overthinking"). Suppressing
 * them cuts chain-of-thought length 27-51% with NO quality loss (NoWait, ConciseRL).
 *
 * This extension uses pi's before_provider_request hook to:
 *   1. Inject a concise-reasoning directive into the payload system message.
 *   2. Apply NoWait logit_bias to suppress reflection tokens (if nowait_tokens.json exists).
 *   3. Optionally cap reasoning via thinking_budget (NOWAIT_THINKING_BUDGET env).
 *
 * Generate nowait_tokens.json with: python3 /opt/agent-governor/gen_nowait_tokens.py
 * (maps reflection keywords -> Qwen token IDs, bias -100).
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readFileSync, existsSync } from "node:fs";
import { join } from "node:path";

const CONCISE_DIRECTIVE = [
	"OUTPUT DISCIPLINE (keep full-depth internal reasoning, minimize terminal output):",
	"Think as deeply as needed internally, but the visible response must be TERSE.",
	"Output only: the action taken, the key result, and the next step. Nothing more.",
	"Do NOT echo your reasoning into the output. No 'let me', no 'let's', no 'wait/hmm/actually',",
	"no verbose explanations, no restating the plan, no repeating prior output. Few lines max.",
	"Long output floods the terminal and causes confusion loops — keep it short and decisive.",
	"Decide -> act -> report briefly -> next. Deep thinking stays internal; the terminal stays clean.",
].join(" ");

export default function (pi: ExtensionAPI) {
	const home = process.env.HOME || "/root";
	const biasFile = join(home, ".pi/agent/nowait_tokens.json");
	let logitBias: Record<string, number> | undefined;
	if (existsSync(biasFile)) {
		try {
			logitBias = JSON.parse(readFileSync(biasFile, "utf8"));
		} catch {
			logitBias = undefined;
		}
	}
	const thinkingBudget = Number(process.env.NOWAIT_THINKING_BUDGET || 0);
	const enabled = process.env.NOWAIT_ENABLED !== "false";

	pi.on("before_provider_request", (event, _ctx) => {
		if (!enabled) return;
		const payload: any = { ...event.payload };

		// 1) inject concise-reasoning directive into the system message
		if (Array.isArray(payload.messages)) {
			const sys = payload.messages.find((m: any) => m.role === "system");
			if (sys) {
				if (typeof sys.content === "string") {
					if (!sys.content.includes("NoWait protocol")) sys.content += "\n\n" + CONCISE_DIRECTIVE;
				} else if (Array.isArray(sys.content)) {
					sys.content = [...sys.content, { type: "text", text: CONCISE_DIRECTIVE }];
				}
			} else {
				payload.messages = [{ role: "system", content: CONCISE_DIRECTIVE }, ...payload.messages];
			}
		}

		// 2) NoWait logit_bias (only if token map present AND endpoint supports it; Qwen rejects it)
		if (logitBias && Object.keys(logitBias).length && process.env.NOWAIT_LOGIT_BIAS === "true") {
			payload.logit_bias = { ...(payload.logit_bias || {}), ...logitBias };
		}

		// 3) thinking-budget cap (Qwen/DashScope thinking_budget) — the supported verbosity lever.
		// Requires max_completion_tokens > thinking_budget; raise the cap if needed.
		if (thinkingBudget > 0) {
			payload.thinking_budget = thinkingBudget;
			delete payload.reasoning_effort; // Qwen rejects reasoning_effort + thinking_budget together
			delete payload.reasoning;
			if (payload.thinkingConfig) delete payload.thinkingConfig;
			const mct = payload.max_completion_tokens || payload.max_tokens || 0;
			if (mct && mct <= thinkingBudget) payload.max_completion_tokens = thinkingBudget + 4096;
		}

		return payload;
	});
}