package com.reviewrag.gateway.controller;

import com.reviewrag.gateway.dto.KnowledgeBaseRequest;
import com.reviewrag.gateway.service.DocumentService;
import com.reviewrag.gateway.service.KnowledgeBaseService;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

import java.util.Map;

/**
 * 知识库管理与文件上传接口。
 */
@RestController
@RequestMapping("/api/knowledge-bases")
public class KnowledgeBaseController {

    private final KnowledgeBaseService knowledgeBaseService;
    private final DocumentService documentService;

    public KnowledgeBaseController(
            KnowledgeBaseService knowledgeBaseService,
            DocumentService documentService) {
        this.knowledgeBaseService = knowledgeBaseService;
        this.documentService = documentService;
    }

    @GetMapping
    public ResponseEntity<?> list() {
        try {
            return ResponseEntity.ok(knowledgeBaseService.listKnowledgeBases());
        } catch (Exception ex) {
            return ResponseEntity.status(502).body(Map.of("error", ex.getMessage()));
        }
    }

    @PostMapping
    public ResponseEntity<?> create(@RequestBody KnowledgeBaseRequest request) {
        try {
            return ResponseEntity.ok(knowledgeBaseService.createKnowledgeBase(request));
        } catch (Exception ex) {
            return ResponseEntity.status(502).body(Map.of("error", ex.getMessage()));
        }
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<?> delete(@PathVariable Long id) {
        try {
            Map<String, Object> vectors = documentService.deleteKbVectors(id);
            knowledgeBaseService.deleteKnowledgeBase(id);
            return ResponseEntity.ok(Map.of("status", "ok", "vectorsDeleted", vectors.get("deleted")));
        } catch (Exception ex) {
            return ResponseEntity.status(502).body(Map.of("error", ex.getMessage()));
        }
    }

    @GetMapping("/{id}/documents")
    public ResponseEntity<?> documents(@PathVariable Long id) {
        try {
            return ResponseEntity.ok(knowledgeBaseService.listDocuments(id));
        } catch (Exception ex) {
            return ResponseEntity.status(502).body(Map.of("error", ex.getMessage()));
        }
    }

    @PostMapping(value = "/{id}/documents", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<?> upload(
            @PathVariable Long id,
            @RequestParam("file") MultipartFile file,
            @RequestParam(value = "startPage", required = false) Integer startPage,
            @RequestParam(value = "endPage", required = false) Integer endPage,
            @RequestParam(value = "useVision", required = false) Boolean useVision) {
        try {
            return ResponseEntity.ok(documentService.uploadAndIngest(
                    id, file, startPage, endPage, useVision));
        } catch (Exception ex) {
            String message = ex.getMessage() == null ? ex.getClass().getSimpleName() : ex.getMessage();
            return ResponseEntity.status(502).body(Map.of("error", message));
        }
    }
}
