"use client";

import React, { useState } from "react";
import { usePathname } from "next/navigation";
import { Sidebar } from "./Sidebar";
import { Icon } from "./Icon";
import Link from "next/link";

export function AppShell({ children }: { children: React.ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const pathname = usePathname();

  // The sign-in page renders bare (no sidebar/top bar).
  if (pathname === "/login") {
    return <>{children}</>;
  }

  return (
    <div className="flex h-dvh overflow-hidden bg-background text-gray-900">
      <Sidebar mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />

      <div className="flex-1 min-w-0 flex flex-col overflow-hidden">
        {/* Top bar */}
        <header className="h-20 bg-white border-b border-gray-200 flex items-center gap-3 px-4 lg:px-8 shrink-0">
          <button
            onClick={() => setMobileOpen(true)}
            className="lg:hidden p-2 -ml-2 text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg"
            aria-label="Open menu"
          >
            <svg
              className="w-5 h-5"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M4 6h16M4 12h16M4 18h16"
              />
            </svg>
          </button>
          <div className="flex-1"><p className="text-xs text-gray-500">Career intelligence</p><p className="text-sm font-medium capitalize">{pathname === '/'?'Your opportunity workspace':pathname.split('/')[1].replaceAll('-',' ')}</p></div>
          <div className="flex items-center gap-3">
            <button aria-label="Toggle light and dark theme" className="p-2 text-gray-600 rounded-lg hover:bg-gray-100" onClick={()=>{const root=document.documentElement;root.dataset.theme=getComputedStyle(root).colorScheme==="dark"?"light":"dark";}}><svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.6" d="M20.9 13A9 9 0 0 1 11 3.1 9 9 0 1 0 20.9 13Z"/></svg></button>
            <Link href="/notifications" aria-label="Open notifications" className="p-2 text-gray-600"><Icon name="bell"/></Link>
            <Link href="/profile" className="text-sm border border-gray-200 rounded-lg px-3 py-2">Your profile</Link>
          </div>
        </header>

        {/* Main content */}
        <main id="main-content" className="flex-1 overflow-y-auto overflow-x-hidden p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
