package com.reviewrag.gateway.dto;

/**
 * 创建会话请求。
 */
public record ChatSessionRequest(Long userId, Long knowledgeBaseId, String title) {
}
