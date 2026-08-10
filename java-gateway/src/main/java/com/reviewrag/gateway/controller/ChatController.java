package com.reviewrag.gateway.controller;

import com.reviewrag.gateway.dto.ChatRequest;
import com.reviewrag.gateway.dto.ChatResponse;
import com.reviewrag.gateway.service.ChatService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/**
 * RAG 问答接口：POST /api/chat。
 */
@RestController
@RequestMapping("/api")
public class ChatController {

    private final ChatService chatService;

    public ChatController(ChatService chatService) {
        this.chatService = chatService;
    }

    @PostMapping("/chat")
    public ResponseEntity<?> chat(@RequestBody ChatRequest request) {
        try {
            ChatResponse response = chatService.chat(request.question(), request.topKOrDefault());
            return ResponseEntity.ok(response);
        } catch (Exception ex) {
            String message = ex.getMessage() == null ? ex.getClass().getSimpleName() : ex.getMessage();
            return ResponseEntity.status(502).body(Map.of("error", message));
        }
    }
}
