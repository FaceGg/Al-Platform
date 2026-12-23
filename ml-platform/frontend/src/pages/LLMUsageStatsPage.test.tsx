import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import LLMUsageStatsPage from "./LLMUsageStatsPage";

const get = vi.hoisted(() => vi.fn());
const post = vi.hoisted(() => vi.fn());

vi.mock("../api/client", () => ({ default: { get, post } }));
vi.mock("../components/AppLayout", () => ({ default: ({ children }: any) => <>{children}</> }));
vi.mock("echarts", () => ({
  getInstanceByDom: vi.fn(() => null),
  init: vi.fn(() => ({ setOption: vi.fn(), resize: vi.fn() })),
}));
vi.mock("../i18n", () => ({
  useI18n: () => ({ lang: "zh", t: {} }),
}));

const baseStats = {
  days: 7,
  summary: { total_calls: 3, failed_calls: 0, prompt_tokens: 100, completion_tokens: 50, total_tokens: 150, avg_latency_ms: 900 },
  by_day: [],
  by_model: [{ model: "deepseek-chat", calls: 3, failed: 0, prompt_tokens: 100, completion_tokens: 50 }],
  by_purpose: [
    { purpose: "chat_stream2", calls: 2, failed: 0, prompt_tokens: 80, completion_tokens: 30 },
    { purpose: "agent_s4", calls: 1, failed: 0, prompt_tokens: 20, completion_tokens: 20 },
    { purpose: "some_future_purpose", calls: 1, failed: 0, prompt_tokens: 1, completion_tokens: 1 },
  ],
};

describe("LLMUsageStatsPage 按用途展示翻译", () => {
  beforeEach(() => {
    get.mockReset();
    post.mockReset();
    get.mockResolvedValue({ data: baseStats });
  });

  it("用途列显示中文模块名并保留原始标识副行", async () => {
    // 2026-12-23 用户反馈：原始 purpose 标识对非技术用户不可读——展示层翻译
    render(<LLMUsageStatsPage />);

    expect(await screen.findByText("AI 对话（流式）")).toBeInTheDocument();
    expect(screen.getByText("智能体建模 S4（评审）")).toBeInTheDocument();
    // 原始标识作为副行保留，便于技术侧对照
    expect(screen.getByText("chat_stream2")).toBeInTheDocument();
    expect(screen.getByText("agent_s4")).toBeInTheDocument();
  });

  it("未登记的新标识兜底显示原文", async () => {
    render(<LLMUsageStatsPage />);

    expect(await screen.findByText("some_future_purpose")).toBeInTheDocument();
  });
});
