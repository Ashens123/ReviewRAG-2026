package com.reviewrag.gateway.dto;

/**
 * 问答请求：问题文本、召回条数、会话 ID（历史落库）与知识库 ID（检索隔离）。
 */
public record ChatRequest(String question, Integer topK, Long sessionId, Long knowledgeBaseId) {

    public int topKOrDefault() {
        return topK == null ? 5 : topK;
    }
}
