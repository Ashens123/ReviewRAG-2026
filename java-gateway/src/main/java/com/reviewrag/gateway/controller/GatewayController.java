package com.reviewrag.gateway.controller;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.OffsetDateTime;
import java.util.Map;

/**
 * ReviewRAG 控制网关基础端点，用于验证服务是否正常启动。
 *
 * <p>会话编排、大模型问答见 {@link ChatController}。</p>
 */
@RestController
@RequestMapping("/api")
public class GatewayController {

    @GetMapping("/ping")
    public Map<String, Object> ping() {
        return Map.of(
                "status", "ok",
                "service", "java-gateway",
                "time", OffsetDateTime.now().toString()
        );
    }
}
