-- 演示种子数据：用户 / 课程 / 知识库 / 文档

INSERT INTO users (id, student_no, name, email)
VALUES (1, '23301148', '高浩宸', '1920385205@qq.com');

INSERT INTO courses (id, name, description)
VALUES (1, '大型平台分析与设计', '智能体系统章节课件');

INSERT INTO knowledge_bases (id, course_id, name, description)
VALUES (1, 1, '智能体系统课程资料', '示例课件知识库');

INSERT INTO documents (id, knowledge_base_id, source_name, file_name, page_count)
VALUES (1, 1, '大型平台分析与设计ch05（智能体系统）.pdf',
        '大型平台分析与设计ch05（智能体系统）.pdf', 95);
