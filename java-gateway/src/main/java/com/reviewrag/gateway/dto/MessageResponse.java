package com.reviewrag.gateway.dto;

import java.time.LocalDateTime;

/**
 * 会话消息记录。
 */
public record MessageResponse(
        Long id,
        String role,
        String content,
        String citationsJson,
        LocalDateTime createdAt) {
}
