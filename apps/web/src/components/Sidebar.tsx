"use client";
import React,{useEffect,useState} from "react";
import Link from "next/link";
import {usePathname,useRouter} from "next/navigation";
import {notifications} from "@/lib/api";
import {signOut} from "./SessionGate";
import {Icon} from "./Icon";
const sections = [
  {label:"Overview",items:[["/","Dashboard","dashboard"],["/actions","Action Center","activity"]]},
  {label:"Opportunities",items:[["/internships","Internship discovery","search"],["/saved","Saved internships","bookmark"],["/freelance","Freelance projects","briefcase"]]},
  {label:"Intelligence",items:[["/discover","Discovery sources","activity"],["/source-history","Discovery history","history"],["/watchlist","Company watchlist","briefcase"],["/imports","Import center","bookmark"],["/duplicate-review","Duplicate review","search"],["/opportunities","Matching insights","search"],["/companies","Companies","briefcase"],["/relationships","Company and recruiter intelligence","user"]]},
  {label:"Career workspace",items:[["/profile","Profile","user"],["/resumes","Resume intelligence","bookmark"],["/applications","Applications","briefcase"],["/outreach","Recruiter outreach","mail"],["/follow-ups","Follow-ups","history"],["/planning","Planning","bookmark"],["/campaigns","Campaigns","briefcase"]]},
  {label:"System",items:[["/notifications","Notifications","bell"],["/preferences","Preferences","settings"],["/command-center","Workflow overview","dashboard"],["/export","Export","briefcase"]]},
];
export function Sidebar({mobileOpen,onClose}:{mobileOpen?:boolean;onClose?:()=>void}) {
  const path=usePathname(),router=useRouter(); const [unread,setUnread]=useState(0);
  const [signOutError, setSignOutError] = useState(false);
  useEffect(()=>{notifications.unreadCount().then(d=>setUnread(d.unread_count)).catch(()=>{});},[]);
  useEffect(()=>{if(!mobileOpen)return;const fn=(e:KeyboardEvent)=>{if(e.key==="Escape")onClose?.();};document.addEventListener("keydown",fn);return()=>document.removeEventListener("keydown",fn);},[mobileOpen,onClose]);
  return <>{mobileOpen && <button className="fixed inset-0 z-40 bg-slate-950/40 lg:hidden" aria-label="Close navigation" onClick={onClose}/>}
    <aside aria-label="Main navigation" className={`fixed inset-y-0 left-0 z-50 w-64 shrink-0 flex flex-col border-r border-slate-200 bg-white transition-transform lg:static lg:translate-x-0 ${mobileOpen?"translate-x-0":"-translate-x-full invisible lg:visible"}`}>
      <div className="h-20 shrink-0 px-6 flex items-center gap-3 border-b border-slate-100"><span className="h-9 w-9 bg-blue-600 text-white rounded-xl flex items-center justify-center font-semibold">O</span><div><Link href="/" className="font-semibold tracking-tight text-gray-900">OpportunityOS</Link><p className="text-xs text-gray-500">Your career workspace</p></div><button className="ml-auto lg:hidden" aria-label="Close menu" onClick={onClose}><Icon name="close"/></button></div>
      <nav className="flex-1 min-h-0 overflow-y-auto px-4 py-5 sidebar-scroll space-y-5">{sections.map(section=><div key={section.label}><p className="px-3 mb-2 text-[10px] font-semibold tracking-[.13em] uppercase text-gray-500">{section.label}</p><div className="space-y-1">{section.items.map(([href,label,icon])=>{const active=href==="/"?path==="/":path.startsWith(href);return <Link key={href} href={href} onClick={onClose} aria-current={active?"page":undefined} className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-[13px] font-medium ${active?"bg-blue-50 text-blue-700":"text-gray-600 hover:bg-slate-50"}`}><Icon name={icon} className="w-[18px] h-[18px] shrink-0"/><span>{label}</span>{href==="/notifications"&&unread>0&&<span className="ml-auto text-xs rounded-full bg-blue-100 px-2 py-0.5">{unread}</span>}</Link>;})}</div></div>)}</nav>
      <div className="shrink-0 px-6 py-4 border-t border-slate-100">
        <button className="text-sm text-gray-600 hover:text-red-700" data-testid="sign-out-button" onClick={async () => {
          setSignOutError(false);
          if (!(await signOut())) {
            setSignOutError(true);
            return;
          }
          router.replace("/login");
          router.refresh();
        }}>Sign out</button>
        {signOutError && <p role="alert" className="mt-1 text-sm text-red-700">Could not sign out. Try again.</p>}
      </div>
    </aside></>;
}
