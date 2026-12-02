import React from "react";
const paths: Record<string,string> = {
  dashboard:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  search:"M21 21l-6-6 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
  bookmark:"M6 3h12v18l-6-4-6 4z", briefcase:"M3 7h18v14H3z M8 7V3h8v4 M3 12h18",
  activity:"M3 12h4l3-8 4 16 3-8h4", user:"M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M4 21v-2a8 8 0 0 1 16 0v2",
  settings:"M4 7h16 M4 17h16 M8 3v8 M16 13v8", bell:"M5 17h14l-2-3V9a5 5 0 0 0-10 0v5z M10 21h4",
  history:"M3 11a9 9 0 1 1 2 7 M3 3v8h8 M12 7v5l3 2", mail:"M3 5h18v14H3z M3 5l9 8 9-8",
  check:"M4 12l5 5L20 6", menu:"M4 6h16 M4 12h16 M4 18h16", close:"M5 5l14 14 M19 5L5 19",
};
export function Icon({name,className="h-5 w-5"}:{name:string;className?:string}) {return <svg aria-hidden="true" className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name] || paths.briefcase}/></svg>;}
