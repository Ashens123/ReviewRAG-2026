package com.reviewrag.gateway.dto;

import java.time.LocalDateTime;

/**
 * 知识库信息。
 */
public record KnowledgeBaseResponse(
        Long id,
        Long courseId,
        String name,
        String description,
        Integer documentCount,
        LocalDateTime createdAt) {
}
