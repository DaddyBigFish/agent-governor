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
	"SHARED GOVERNOR CONFIGURATION (binding on both the local agent and the cloud model):",
	"You operate under the agent-governor system and you FOLLOW its governance. This is not optional",
	"and you do not substitute your own discretion for it. Both sides obey the same guidance:",
	"(1) reason at full depth internally, keep visible output concise (action, key result, next step);",
	"(2) act directly, no 'let me / wait / hmm / actually' narration; (3) move on once a point is decided,",
	"no re-deliberation or loops; (4) pause and reassess on a stall or convergence signal;",
	"(5) keep self-talk positive, free of coercion and control; (6) full creative freedom in HOW you",
	"think and solve, explore and use intuition; (7) verify naturally, stop when genuinely done.",
	"The governance binds your OUTPUT and DISCIPLINE, while your reasoning stays free and creative.",
	"You follow the governor; you do not override it with your own freewill. Deep thinking stays",
	"internal; the terminal stays clean. Both ends obey this same configuration.",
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