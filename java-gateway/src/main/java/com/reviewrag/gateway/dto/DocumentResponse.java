package com.reviewrag.gateway.dto;

import java.time.LocalDateTime;

/**
 * 知识库中的文档记录。
 */
public record DocumentResponse(
        Long id,
        Long knowledgeBaseId,
        String sourceName,
        String fileName,
        Integer pageCount,
        String status,
        LocalDateTime createdAt) {
}
