# 小工具集合平台

一个 React + TypeScript 的个人工具广场，用来集中展示和管理常用小工具。

当前公开版本通过 GitHub Pages 提供静态页面：

https://yxqhuqin222-star.github.io/paltform/#/

## 当前能力

- 首页「工具广场」展示工具卡片，支持按工具名称或描述搜索。
- 支持按分类筛选工具，当前默认分类包括「实用工具」和「文字处理」。
- 工具卡片支持三类入口：占位工具、内置或详情页工具、外部链接工具。
- 当前内置示例工具里，「人效成本监控」会打开外部 GitHub Pages 页面：https://yxqhuqin222-star.github.io/renxiao/。
- 「高中周报」可以从工具广场打开。请在运行周报的 Mac 上双击「启动本地平台.command」，上传一份底表并更新总表。导出的渠道图片 ZIP 保存在本机的「下载」文件夹。
- 从本地服务发布的周报按日期出现在「高中周报 → 已发布周报」，提供当天的 Excel 和图片 ZIP。本地工具清单保存后也会同步到公开站点。
- GitHub Pages 工具广场提供「初中周报」入口。上传 Excel、保存历史期次和生成 PNG 由运行「启动本地平台.command」的 Mac 处理。
- 工具管理页支持添加、编辑、删除工具，创建或删除分类，并支持导入、导出工具配置 JSON。
- 管理页「数据管理 → 保存到网站」可用 GitHub Token 将当前工具配置写入 docs/toolbox-state.json，并同步 public/toolbox-state.json 作为后续构建源；Token 只在本次浏览器请求中使用，不写入代码。保存成功后需等待 GitHub Pages 重新构建生效。
- 路由使用 HashRouter，适合部署在 GitHub Pages 这类子路径静态托管环境。

## 公开页面文件

GitHub Pages 使用 main 分支的 docs/ 目录：

    docs/
    index.html
    routes.json
    assets/
    logos/
    toolbox-state.json
    favicon.svg
    icons.svg

docs/index.html 当前加载相对路径资源，便于在 https://yxqhuqin222-star.github.io/paltform/ 下运行。

## 本地开发

    npm install
    npm run dev

常用检查：

    npm run build
    npm run typecheck

## 目录结构

    src/
      index.tsx      React 入口，包含 HashRouter
      app.tsx        路由配置
      components/    通用组件和基础 UI 组件
      data/topbar.ts 默认工具清单
      hooks/         工具状态、导入导出等 hooks
      pages/         HomePage、ToolDetailPage、ManagePage、NotFoundPage

    shared/static/   平台私有源资源说明，不作为公开匿名资源目录
    public/          公开静态资源
    docs/            GitHub Pages 静态产物
    scripts/         构建、token 替换和旧地址迁移脚本

## 初中周报数据

- 底表包含「线索渠道二级分类」「价体」「流量期次」「年级」，以及「例子量」「主动加微率」中的至少一列。两个指标独立保存历史期次，出图期次以例子量为准，缺少对应主动加微率的期次显示「—」。例子量每次追加一个新期次，主动加微率支持一次补充多个期次。重复导入相同数据可重试，同名期次数据有差异时提示核对。
- 在每个渠道价体组合内，年级占比为年级例子量除以该行合计。「较上期」比较相邻期次的合计量，缺少记录或比较基数时用「—」标记。
- 主动加微率图片按渠道、价体和期次展示初一、初二、初三及源表「聚合主动加微率」列，保留一位小数。聚合值是初一至初三合并结果，直接读取源表，不再计算。
- 大模型外呼价体 0 归入 AI托管价体 0。例子量按期次、年级相加。主动加微率图归为 AI托管-0；同一期次、年级有两个来源时并列显示各自百分比并标注来源，不合成一个率。
- 初中周报图片用红点标记各列的期间最低值，用橙色倒三角标记相邻期次的下降。当前显示阈值为例子量下降至少 30%、主动加微率下降至少 10 个百分点。
- 初中周报生成图片时，从 [业务知识总表](../../tech-docs/knowledge-base/wiki/业务知识总表.md) 读取年级占比的分子分母。
- 初中周报模块新增「全渠道对比图」，使用单独的最新渠道价体明细表输入，按渠道、价体和期次合成一张图。主动加微率直接读取本次最新表中的聚合值，不计算或回退到历史底稿；单例子结算成本有年级明细时按例子量加权。只在最新期次显示较上期变化，两项均按本期 ÷ 上期 − 1 计算并显示整数百分比。正数红色、负数绿色、零值灰色；大模型外呼和 AI托管置于图的底部。原有周报上传和两项图片导出保留。
- 图片按两列网格排版：同渠道的价体并排，渠道块在当前行放不下时换行，使用苹方简体。出图排除常规外呼的价体 1、18.8、57.6，外部微转-社群的价体 1、18.8，大模型外呼的价体 9.9，以及 LEC内测的价体 18.8。
- `scripts/junior_weekly_report.py` 由共用本机服务调用。底稿存放在本机的 `~/Library/Application Support/paltform/junior-weekly-report/history.json`，上传和下载在本机完成。历史底稿兼容原例子量格式，首次导入主动加微率后保存两个指标。上传更新后自动将可用的 PNG 保存到本机下载文件夹（`~/Downloads`），也可通过页面分别重新导出。

## 部署说明

本项目的公开静态页面以 GitHub Pages 为主，不在本 README 中执行部署。

如果需要重新生成 docs/：

    npm run build

旧 CloudBase 路径 /app/paltform 只保留迁移提示页用途。scripts/deploy-cloudbase.sh 会生成一个提示用户跳转到 GitHub Pages 新地址的页面，并部署到 CloudBase 子路径；运行该脚本会修改外部 CloudBase 状态，执行前需要单独确认。

## 技术栈

- React 19
- TypeScript
- Vite
- Tailwind CSS v4
- shadcn/ui 风格基础组件
- lucide-react
- framer-motion
- react-router-dom
