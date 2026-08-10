package com.reviewrag.gateway.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.ai.tool.ToolCallback;
import org.springframework.ai.tool.ToolCallbackProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;

/**
 * 文件上传与知识库入库编排：保存文件 → 调 MCP index_pdf → 回写文档记录。
 */
@Service
public class DocumentService {

    private static final long MAX_FILE_SIZE = 50L * 1024 * 1024;

    private final ToolCallbackProvider toolCallbackProvider;
    private final ObjectMapper objectMapper;
    private final KnowledgeBaseService knowledgeBaseService;
    private final String uploadDir;

    public DocumentService(
            ToolCallbackProvider toolCallbackProvider,
            ObjectMapper objectMapper,
            KnowledgeBaseService knowledgeBaseService,
            @Value("${reviewrag.upload-dir:D:/ReviewRAG/uploads}") String uploadDir) {
        this.toolCallbackProvider = toolCallbackProvider;
        this.objectMapper = objectMapper;
        this.knowledgeBaseService = knowledgeBaseService;
        this.uploadDir = uploadDir;
    }

    public Map<String, Object> uploadAndIngest(
            Long knowledgeBaseId,
            MultipartFile file,
            Integer startPage,
            Integer endPage,
            Boolean useVision) throws Exception {
        String originalName = file.getOriginalFilename() == null ? "upload.pdf" : file.getOriginalFilename();
        if (!originalName.toLowerCase().endsWith(".pdf")) {
            throw new IllegalArgumentException("仅支持 PDF 文件");
        }
        if (file.getSize() > MAX_FILE_SIZE) {
            throw new IllegalArgumentException("文件大小不能超过 50MB");
        }

        String safeName = originalName.replaceAll("[\\\\/:*?\"<>|]", "_");
        Path dir = Path.of(uploadDir, String.valueOf(knowledgeBaseId));
        Files.createDirectories(dir);
        Path target = dir.resolve(safeName);
        file.transferTo(target.toFile());

        ToolCallback ingestTool = findTool("index_pdf");
        if (ingestTool == null) {
            throw new IllegalStateException("MCP 工具 index_pdf 未注册，请确认 Python MCP Server 已启动。");
        }
        Map<String, Object> args = new HashMap<>();
        args.put("file_path", target.toString());
        args.put("knowledge_base_id", knowledgeBaseId);
        if (startPage != null) {
            args.put("start_page", startPage);
        }
        if (endPage != null) {
            args.put("end_page", endPage);
        }
        args.put("use_vision", useVision == null || useVision);

        String toolResult = ingestTool.call(objectMapper.writeValueAsString(args));
        JsonNode root = unwrapToolResult(toolResult);
        if (!"ok".equals(root.path("status").asText())) {
            throw new IllegalStateException("入库失败: " + toolResult);
        }

        int pages = root.path("pages").size();
        int chunks = root.path("total_chunks").asInt();
        Long documentId = knowledgeBaseService.insertDocument(
                knowledgeBaseId, originalName, safeName, pages);
        return Map.of(
                "documentId", documentId == null ? -1 : documentId,
                "pages", pages,
                "chunks", chunks,
                "status", "ready");
    }

    public Map<String, Object> deleteKbVectors(Long knowledgeBaseId) throws Exception {
        ToolCallback tool = findTool("delete_knowledge_base");
        if (tool == null) {
            return Map.of("status", "skipped");
        }
        String toolResult = tool.call(objectMapper.writeValueAsString(Map.of(
                "knowledge_base_id", knowledgeBaseId)));
        JsonNode root = unwrapToolResult(toolResult);
        return Map.of(
                "status", root.path("status").asText("error"),
                "deleted", root.path("deleted").asInt(0));
    }

    private JsonNode unwrapToolResult(String toolResult) throws Exception {
        JsonNode node = objectMapper.readTree(toolResult);
        if (node.isArray() && node.size() > 0 && node.get(0).has("text")) {
            return objectMapper.readTree(node.get(0).path("text").asText());
        }
        return node;
    }

    private ToolCallback findTool(String suffix) {
        for (ToolCallback callback : toolCallbackProvider.getToolCallbacks()) {
            if (callback.getToolDefinition().name().endsWith(suffix)) {
                return callback;
            }
        }
        return null;
    }
}
