---
name: fullstack-cockpit-generator
description: >
  根据 Figma/React 参考代码，自动生成完整的 Vue3 + Spring Boot 全栈项目。
  包含前端界面还原、后端 REST API、数据库 Schema、演示数据、运行脚本及文档。
  支持环境自适应（自动降级 Spring Boot 版本、H2/MySQL 双数据库适配）。
---

# Fullstack Cockpit Generator

## 能力概述

本 Skill 用于将一套前端设计稿（Figma 导出的 React 代码或类似前端原型）转化为**可运行的前后端分离全栈项目**。

输出物包含：
- **Frontend**: Vue 3 + Vite + TypeScript + Vue Router + Axios + 自定义 SVG 图表
- **Backend**: Spring Boot + MyBatis-Plus + 数据库（H2 或 MySQL）
- **Database**: Schema + Demo Data 初始化脚本
- **Scripts**: 一键启动脚本（Windows `.bat`）
- **Docs**: README + API 调用指南

## 使用方式

用户只需提供：
1. 设计稿代码文件夹路径（如 `figma_original/`）
2. 目标输出根目录（如当前工作目录）

然后调用本 Skill，即可全自动生成并运行项目。

## 执行流程

### Phase 1: 需求分析

1. **读取设计稿代码**
   - 遍历 `figma_original/src/app/pages/` 下的所有页面组件
   - 识别主页面（Home/Dashboard）和子工具页面（Module1~N）
   - 记录每个页面的：标题、数据卡片、表格列、图表类型、状态标签、颜色主题

2. **确定模块数量与数据结构**
   - 统计子页面数量 → 确定 `ModuleNController` 数量
   - 为每个模块提取核心数据实体（如场景、冲突、策略、任务、模型等）
   - 为每个实体设计数据库表结构（字段类型、主键、状态字段）

3. **技术栈决策**
   - 前端固定使用 Vue 3 + Vite + TS + Composition API
   - 后端根据环境 Java 版本自动适配：
     - Java 17+ → Spring Boot 3.x + `mybatis-plus-spring-boot3-starter`
     - Java 8~16 → Spring Boot 2.7.x + `mybatis-plus-boot-starter`
   - 数据库根据环境自动适配：
     - 无 MySQL 时 → H2 内存数据库（MODE=MySQL）
     - 有 MySQL 时 → 保留 MySQL 配置

### Phase 2: 前端工程生成

1. **初始化项目结构**
   ```
   frontend/
   ├── package.json          # Vue 3 + Vite + Axios + Vue Router
   ├── vite.config.ts        # 含 /@ alias + /api proxy
   ├── tsconfig.json
   ├── index.html
   └── src/
       ├── main.ts
       ├── App.vue
       ├── api/
       │   ├── request.ts    # Axios 实例，baseURL='/api'
       │   └── modules.ts    # 按模块组织的 API 方法
       ├── components/
       │   └── Layout.vue    # 顶部导航 + 面包屑 + 页脚时钟
       ├── router/
       │   └── index.ts      # 路由表（Home + Module1~N）
       ├── views/
       │   ├── Home.vue      # 仪表盘 + 模块入口卡片
       │   ├── Module1.vue   # 子工具界面 1
       │   └── ...
       └── styles/
           └── theme.css     # CSS 变量 + 通用组件类
   ```

2. **主题还原**
   - 提取设计稿中的主色调、背景色、强调色
   - 使用 CSS 变量（`--bg-primary`, `--accent-cyan` 等）
   - 统一类名：`.card`, `.btn`, `.badge`, `.progress-bar`, `.tabs`, `.data-table`

3. **图表策略**
   - **不使用外部图表库**（避免依赖臃肿）
   - 折线图 → `<svg><polyline>` + 坐标轴 div
   - 柱状图 → flex 布局 + div 高度百分比
   - 雷达图 → `<svg><polygon>` 计算顶点坐标
   - 饼图/环形图 → SVG `<circle>` + `stroke-dasharray`

4. **Axios 封装**
   - `request.ts`: 创建 axios 实例，`baseURL: '/api'`
   - `modules.ts`: 导出 `api` 对象，按模块分组（`api.module1.scenarios()` 等）
   - 页面 `onMounted` 中调用 API，解构 `res.data.data`

### Phase 3: 后端工程生成

1. **初始化项目结构**
   ```
   backend/
   ├── pom.xml
   └── src/main/
       ├── java/com/cockpit/
       │   ├── CockpitApplication.java
       │   ├── config/CorsConfig.java          # 允许跨域 /*
       │   ├── common/R.java                   # 统一响应包装 R<T>
       │   ├── controller/
       │   │   ├── DashboardController.java
       │   │   └── Module1Controller.java ~ ModuleNController.java
       │   ├── entity/                         # @TableName + @Data
       │   └── mapper/                         # BaseMapper<T> + @Mapper
       └── resources/
           ├── application.yml
           └── db/
               ├── schema.sql
               └── data.sql
   ```

2. **Controller 设计原则**
   - 每个模块一个 Controller，`@RequestMapping("/api/moduleN")`
   - 每个实体提供一个 `GET` 列表接口
   - Dashboard 提供聚合指标接口 `GET /api/dashboard`
   - 返回类型统一为 `R<List<Entity>>` 或 `R<Map<String, Object>>`

3. **Entity & Mapper**
   - 使用 Lombok `@Data` 减少样板代码
   - MyBatis-Plus `@TableName` 映射表名
   - Mapper 继承 `BaseMapper<T>`，无需手写 SQL

4. **数据库适配策略**

   **H2 模式（默认）**：
   ```yaml
   spring:
     datasource:
       url: jdbc:h2:mem:cockpit_db;MODE=MySQL;DB_CLOSE_DELAY=-1;NON_KEYWORDS=VALUE
       driver-class-name: org.h2.Driver
       username: sa
       password:
     sql:
       init:
         mode: always
         schema-locations: classpath:db/schema.sql
         data-locations: classpath:db/data.sql
     h2:
       console:
         enabled: true
         path: /h2-console
   ```

   **MySQL 模式（预留）**：
   ```yaml
   # 注释掉 H2，解开以下配置
   datasource:
     url: jdbc:mysql://localhost:3306/cockpit_db?useUnicode=true&characterEncoding=utf-8&serverTimezone=Asia/Shanghai&useSSL=false
     username: root
     password: root
     driver-class-name: com.mysql.cj.jdbc.Driver
   ```

5. **SQL 兼容性处理**
   - **移除** `CREATE DATABASE IF NOT EXISTS` 和 `USE database_name;`（H2 不支持，且 JDBC URL 已指定库）
   - **保留** `AUTO_INCREMENT`（H2 MySQL 模式支持）
   - **注意保留字**：如列名为 `value`，需在 H2 URL 中加 `NON_KEYWORDS=VALUE`
   - `TINYINT(1)` 可保留，H2 MySQL 模式兼容

6. **Java 8 兼容性清单**
   - 禁用 `Map.of()`（Java 9+），改用 `new HashMap<>()` + `put()`
   - 禁用 `List.of()`, `Set.of()`
   - 禁用 `var` 关键字
   - Spring Boot 2.x 使用 `javax.*` 而非 `jakarta.*`（本项目未使用 JPA，不受影响）

### Phase 4: 构建与运行

1. **前端依赖安装**
   ```bash
   cd frontend
   npm install
   ```

2. **前端启动**
   ```bash
   npm run dev
   # 默认端口 5173，含 /api -> localhost:8080 代理
   ```

3. **后端编译**
   ```bash
   cd backend
   mvn clean package -DskipTests
   ```

4. **后端启动**
   ```bash
   java -jar target/cockpit-backend-1.0.0.jar
   # 默认端口 8080
   ```

5. **端口冲突处理**
   - 若 5173 被占用，Vite 会自动尝试 5174、5175...
   - 若需强制释放：Windows 下 `taskkill /F /IM node.exe`

### Phase 5: 交付物清单

生成以下文件（相对项目根目录）：

```
README.md                           # 项目说明
API调用与启动指南.md                # 接口清单与调用示例
start-all.bat                       # Windows 一键启动前后端
start-backend.bat                   # 编译并启动后端
start-frontend.bat                  # 安装依赖并启动前端
frontend/                           # 完整 Vue3 工程
backend/                            # 完整 Spring Boot 工程
├── target/cockpit-backend-1.0.0.jar  # 可执行 JAR
├── backend.log                     # 后端运行日志
└── frontend/frontend.log           # 前端运行日志
```

## 关键设计决策

| 决策点 | 选择 | 理由 |
|--------|------|------|
| 图表方案 | 纯 SVG + CSS | 避免引入 ECharts/Recharts 等重型库，保持构建轻量化 |
| 数据库 | H2 内存（默认） | 零配置运行，降低首次使用门槛；MySQL 配置预留 |
| Java 版本适配 | 自动降级到 Spring Boot 2.7 | 兼容 Java 8，覆盖更多企业环境 |
| 状态管理 | 无 Pinia/Vuex | 各页面独立调用 API，数据流简单清晰 |
| CSS 方案 | 纯 CSS 变量 + 工具类 | 不引入 Tailwind/SCSS，减少构建依赖 |

## 故障排除指南

| 现象 | 原因 | 解决 |
|------|------|------|
| `Map.of()` 编译错误 | Java 8 不支持 | 替换为 `new HashMap<>()` |
| H2 报 `Syntax error in SQL statement` | 保留字冲突（如 `value`） | JDBC URL 加 `NON_KEYWORDS=VALUE` |
| H2 报 `CREATE DATABASE` 错误 | H2 不支持该语法 | 删除 schema.sql 中的 `CREATE DATABASE` 和 `USE` |
| 前端 `@/components/xxx` 找不到 | Vite alias 未配置 | `vite.config.ts` 中补充 `resolve.alias` |
| 前端页面空白，Network 无请求 | 路由或 Layout 未挂载 | 检查 `router/index.ts` 的 `component` 导入路径 |
| `Port 5173 is in use` | 旧 Node 进程未退出 | `taskkill /F /IM node.exe` 后重试 |
| 后端 `Content-Type` 无 charset | Spring Boot 默认行为 | 浏览器会自动按 UTF-8 解析 JSON，无需处理 |

## 扩展建议

- **鉴权**：可在 `request.ts` 中添加 `Authorization` Header，后端添加 JWT 过滤器
- **分页**：将 `selectList(null)` 替换为 `selectPage(page, wrapper)`，前端添加分页组件
- **WebSocket**：模块中的实时事件流可从轮询升级为 WebSocket 推送
- **Docker**：添加 `Dockerfile` + `docker-compose.yml`，实现一键容器化部署
