"use client";

import * as React from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";

export interface HeaderNavItem {
  label: string;
  href: string;
  active?: boolean;
  onClick?: (e: React.MouseEvent<HTMLAnchorElement>) => void;
}

export function AnimatedHeaderNav({
  items,
  ariaLabel,
  className,
}: {
  items: HeaderNavItem[];
  ariaLabel: string;
  className?: string;
}) {
  return (
    <nav aria-label={ariaLabel} className={cn("items-center", className)}>
      <ul className="header-anim-nav">
        {items.map((item) => {
          const isHash = item.href.startsWith("#");
          if (isHash) {
            return (
              <li key={item.href + item.label}>
                <a
                  href={item.href}
                  onClick={item.onClick}
                  data-active={item.active ? "true" : "false"}
                  className="header-anim-link"
                >
                  {item.label}
                </a>
              </li>
            );
          }
          return (
            <li key={item.href + item.label}>
              <Link
                href={item.href}
                onClick={item.onClick}
                data-active={item.active ? "true" : "false"}
                className="header-anim-link"
              >
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
