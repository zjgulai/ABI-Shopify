import type { Metadata } from "next";
import type { ReactNode } from "react";
import "../styles/tokens.css";

export const metadata: Metadata = {
  title: "ABI-Shopify OS — 多店铺智能经营工作台",
  description: "面向多租户、多品牌与多店铺的经营驾驶舱与审批变更控制面骨架（禁用纯白与渐变）。",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
