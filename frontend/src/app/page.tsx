"use client";

import { useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

interface ReviewResult {
review_id: string;
status: string;
language: string;
code_units_count: number;
issue_summary: string;
overall_severity: string;
overall_compliance: string;
suggestions_count: number;
needs_human_review: boolean;
}

interface DetailedResult {
review_id: string;
status: string;
language: string;
code_units: Array<{ id: string; name: string; content: string; category: string }>;
issue_findings: Array<{
  unit_id: string;
  severity: string;
  issue_type: string;
  description: string;
  fix_hint: string;
}>;
issue_summary: string;
overall_severity: string;
standard_findings: Array<{
  unit_id: string;
  status: string;
  standard: string;
  issue: string;
  recommendation: string;
}>;
missing_standards: string[];
overall_compliance: string;
suggestions: Array<{
  unit_id: string;
  original_code: string;
  suggested_code: string;
  reason: string;
  priority: string;
}>;
version_diff: string;
needs_human_review: boolean;
errors: string[];
}

const SEVERITY_COLORS: Record<string, string> = {
  critical: "bg-red-100 text-red-800 border-red-300",
  high: "bg-red-100 text-red-800 border-red-300",
  medium: "bg-yellow-100 text-yellow-800 border-yellow-300",
  low: "bg-blue-100 text-blue-800 border-blue-300",
  info: "bg-gray-100 text-gray-800 border-gray-300",
  none: "bg-green-100 text-green-800 border-green-300",
};

const COMPLIANCE_COLORS: Record<string, string> = {
  compliant: "bg-green-100 text-green-800",
  non_compliant: "bg-red-100 text-red-800",
  needs_review: "bg-yellow-100 text-yellow-800",
};

export default function Home() {
  const [codeText, setCodeText] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<ReviewResult | null>(null);
  const [detail, setDetail] = useState<DetailedResult | null>(null);
  const [activeTab, setActiveTab] = useState("code_units");
  const [feedbackStatus, setFeedbackStatus] = useState("");

  const handleSubmit = async () => {
    if (!codeText.trim()) return;
    setLoading(true);
    setResult(null);
    setDetail(null);
    try {
      const resp = await fetch(`${API_BASE}/api/v1/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: codeText, with_human_review: true }),
      });
      const data = await resp.json();
      setResult(data);

      const detailResp = await fetch(`${API_BASE}/api/v1/review/${data.review_id}`);
      const detailData = await detailResp.json();
      setDetail(detailData);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleFeedback = async (decision: string) => {
    if (!result) return;
    try {
      await fetch(`${API_BASE}/api/v1/review/${result.review_id}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          reviewer: "审核人",
          decision,
          comments: "",
        }),
      });
      setFeedbackStatus(decision === "approve" ? "已批准" : "已驳回");
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white shadow-sm border-b">
        <div className="max-w-7xl mx-auto px-4 py-4">
          <h1 className="text-2xl font-bold text-gray-900">
            多Agent智能代码审查系统
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            结构提取 → 问题检测 → 规范检查 → 重构建议
          </p>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* 左侧：输入区域 */}
          <div>
            <div className="bg-white rounded-lg shadow p-6">
              <h2 className="text-lg font-semibold mb-4">代码输入</h2>
              <textarea
                className="w-full h-96 border rounded-lg p-4 text-sm font-mono resize-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                placeholder="请粘贴代码内容..."
                value={codeText}
                onChange={(e) => setCodeText(e.target.value)}
              />
              <div className="mt-4 flex items-center justify-between">
                <span className="text-sm text-gray-500">
                  {codeText.length} 字符
                </span>
                <button
                  onClick={handleSubmit}
                  disabled={loading || !codeText.trim()}
                  className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition"
                >
                  {loading ? "审查中..." : "开始审查"}
                </button>
              </div>
            </div>
          </div>

          {/* 右侧：结果区域 */}
          <div>
            {loading && (
              <div className="bg-white rounded-lg shadow p-12 text-center">
                <div className="animate-spin w-12 h-12 border-4 border-blue-500 border-t-transparent rounded-full mx-auto" />
                <p className="mt-4 text-gray-600">
                  多Agent流水线正在审查代码...
                </p>
                <p className="text-sm text-gray-400 mt-2">
                  结构提取 → 问题检测 → 规范检查 → 重构建议
                </p>
              </div>
            )}

            {result && !loading && (
              <div className="space-y-4">
                {/* 概览卡片 */}
                <div className="bg-white rounded-lg shadow p-6">
                  <h2 className="text-lg font-semibold mb-4">审查概览</h2>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="text-center p-3 bg-gray-50 rounded">
                      <div className="text-2xl font-bold text-blue-600">
                        {result.code_units_count}
                      </div>
                      <div className="text-sm text-gray-500">代码单元</div>
                    </div>
                    <div className="text-center p-3 bg-gray-50 rounded">
                      <div className="text-2xl font-bold text-orange-600">
                        {result.suggestions_count}
                      </div>
                      <div className="text-sm text-gray-500">重构建议</div>
                    </div>
                    <div
                      className={`text-center p-3 rounded border ${SEVERITY_COLORS[result.overall_severity] || ""}`}
                    >
                      <div className="text-sm font-semibold">严重等级</div>
                      <div className="text-lg font-bold uppercase">
                        {result.overall_severity}
                      </div>
                    </div>
                    <div
                      className={`text-center p-3 rounded ${COMPLIANCE_COLORS[result.overall_compliance] || ""}`}
                    >
                      <div className="text-sm font-semibold">规范状态</div>
                      <div className="text-lg font-bold">
                        {result.overall_compliance === "compliant"
                          ? "合规"
                          : result.overall_compliance === "non_compliant"
                            ? "不合规"
                            : "待审查"}
                      </div>
                    </div>
                  </div>
                  <p className="mt-4 text-sm text-gray-600">
                    {result.issue_summary}
                  </p>
                </div>

                {/* 人工审核 */}
                {result.needs_human_review && !feedbackStatus && (
                  <div className="bg-amber-50 border border-amber-200 rounded-lg p-4">
                    <h3 className="font-semibold text-amber-800">
                      需要人工审核
                    </h3>
                    <p className="text-sm text-amber-700 mt-1">
                      检测到高严重性问题，请人工审核后决定。
                    </p>
                    <div className="mt-3 flex gap-3">
                      <button
                        onClick={() => handleFeedback("approve")}
                        className="px-4 py-2 bg-green-600 text-white rounded hover:bg-green-700 text-sm"
                      >
                        批准通过
                      </button>
                      <button
                        onClick={() => handleFeedback("reject")}
                        className="px-4 py-2 bg-red-600 text-white rounded hover:bg-red-700 text-sm"
                      >
                        驳回
                      </button>
                    </div>
                  </div>
                )}
                {feedbackStatus && (
                  <div className="bg-green-50 border border-green-200 rounded-lg p-4">
                    <p className="text-green-800 font-semibold">
                      {feedbackStatus}
                    </p>
                  </div>
                )}

                {/* 详情标签页 */}
                {detail && (
                  <div className="bg-white rounded-lg shadow">
                    <div className="border-b flex">
                      {["code_units", "issues", "standards", "suggestions"].map(
                        (tab) => (
                          <button
                            key={tab}
                            onClick={() => setActiveTab(tab)}
                            className={`px-4 py-3 text-sm font-medium border-b-2 transition ${
                              activeTab === tab
                                ? "border-blue-500 text-blue-600"
                                : "border-transparent text-gray-500 hover:text-gray-700"
                            }`}
                          >
                            {tab === "code_units"
                              ? "代码单元"
                              : tab === "issues"
                                ? "问题"
                                : tab === "standards"
                                  ? "规范"
                                  : "建议"}
                          </button>
                        )
                      )}
                    </div>

                    <div className="p-4 max-h-96 overflow-y-auto">
                      {activeTab === "code_units" &&
                        detail.code_units.map((c, i) => (
                          <div key={i} className="mb-3 p-3 bg-gray-50 rounded">
                            <div className="flex justify-between items-center">
                              <span className="font-medium text-sm">
                                {c.name}
                              </span>
                              <span className="text-xs px-2 py-1 bg-blue-100 text-blue-700 rounded">
                                {c.category}
                              </span>
                            </div>
                            <p className="text-sm text-gray-600 mt-1 line-clamp-3">
                              {c.content}
                            </p>
                          </div>
                        ))}

                      {activeTab === "issues" &&
                        detail.issue_findings.map((r, i) => (
                          <div
                            key={i}
                            className={`mb-3 p-3 rounded border ${SEVERITY_COLORS[r.severity] || ""}`}
                          >
                            <div className="flex justify-between">
                              <span className="font-medium text-sm">
                                {r.issue_type}
                              </span>
                              <span className="text-xs font-bold uppercase">
                                {r.severity}
                              </span>
                            </div>
                            <p className="text-sm mt-1">{r.description}</p>
                            {r.fix_hint && (
                              <p className="text-xs mt-1 opacity-75">
                                修复建议: {r.fix_hint}
                              </p>
                            )}
                          </div>
                        ))}

                      {activeTab === "standards" && (
                        <>
                          {detail.missing_standards.length > 0 && (
                            <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded">
                              <p className="font-medium text-red-800 text-sm">
                                缺失规范:
                              </p>
                              <ul className="list-disc list-inside text-sm text-red-700">
                                {detail.missing_standards.map((m, i) => (
                                  <li key={i}>{m}</li>
                                ))}
                              </ul>
                            </div>
                          )}
                          {detail.standard_findings.map((f, i) => (
                            <div
                              key={i}
                              className={`mb-3 p-3 rounded ${COMPLIANCE_COLORS[f.status] || ""}`}
                            >
                              <p className="font-medium text-sm">{f.issue}</p>
                              <p className="text-xs mt-1">
                                规范: {f.standard}
                              </p>
                              {f.recommendation && (
                                <p className="text-xs mt-1">
                                  建议: {f.recommendation}
                                </p>
                              )}
                            </div>
                          ))}
                        </>
                      )}

                      {activeTab === "suggestions" &&
                        detail.suggestions.map((s, i) => (
                          <div
                            key={i}
                            className="mb-3 p-3 bg-gray-50 rounded border"
                          >
                            <div className="flex justify-between items-center">
                              <span className="font-medium text-sm">
                                {s.reason}
                              </span>
                              <span
                                className={`text-xs px-2 py-1 rounded ${SEVERITY_COLORS[s.priority] || ""}`}
                              >
                                {s.priority}
                              </span>
                            </div>
                            {s.original_code && (
                              <div className="mt-2 text-sm">
                                <span className="text-red-600 line-through">
                                  {s.original_code}
                                </span>
                              </div>
                            )}
                            <div className="mt-1 text-sm text-green-700">
                              {s.suggested_code}
                            </div>
                          </div>
                        ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
