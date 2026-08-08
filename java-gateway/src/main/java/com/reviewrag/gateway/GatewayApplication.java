package com.reviewrag.gateway;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * ReviewRAG 校园复习智能辅导系统 —— Java 控制网关入口。
 *
 * <p>后续在此工程内扩展：会话编排、大模型调用（Spring AI）、
 * MCP Client（连接 python-mcp-server）与 Milvus / MySQL 业务接入。</p>
 */
@SpringBootApplication
public class GatewayApplication {

    public static void main(String[] args) {
        SpringApplication.run(GatewayApplication.class, args);
    }
}
