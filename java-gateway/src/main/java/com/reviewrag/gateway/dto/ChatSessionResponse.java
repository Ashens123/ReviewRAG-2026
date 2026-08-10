package com.reviewrag.gateway.dto;

/**
 * 会话创建响应。
 */
public record ChatSessionResponse(
        Long id,
        Long userId,
        Long knowledgeBaseId,
        String title) {
}
