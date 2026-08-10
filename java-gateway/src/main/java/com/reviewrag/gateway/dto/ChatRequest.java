package com.reviewrag.gateway.dto;

/**
 * 问答请求：问题文本、可选召回条数与可选会话 ID（用于历史落库）。
 */
public record ChatRequest(String question, Integer topK, Long sessionId) {

    public int topKOrDefault() {
        return topK == null ? 5 : topK;
    }
}
