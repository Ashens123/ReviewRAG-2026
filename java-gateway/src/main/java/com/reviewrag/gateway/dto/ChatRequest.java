package com.reviewrag.gateway.dto;

/**
 * 问答请求：问题文本与可选召回条数。
 */
public record ChatRequest(String question, Integer topK) {

    public int topKOrDefault() {
        return topK == null ? 5 : topK;
    }
}
