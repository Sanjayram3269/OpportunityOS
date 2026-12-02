"use client";
import React,{useState} from "react";
import {profiles} from "@/lib/api";
import {useApi} from "@/lib/hooks";
import {OPPORTUNITY_TYPE_LABELS, type Profile} from "@/lib/types";
import {Button,Card,CardContent,ErrorState,Spinner} from "@/components/ui";
import {Icon} from "@/components/Icon";
const fields: [keyof Profile,string,string?][] = [["name","Full name"],["email","Email address","email"],["headline","Headline"],["phone","Phone (optional)"],["current_city","Current city"],["degree","Degree"],["field_of_study","Field of study"],["institution","Institution"],["graduation_year","Graduation year","number"],["skills_summary","Skills"],["github_url","GitHub URL (optional)","url"],["linkedin_url","LinkedIn URL (optional)","url"],["portfolio_url","Portfolio URL (optional)","url"]];
export function ProfilePage(){
 const data=useApi(()=>profiles.list(),[]);const profile=data.data?.[0];
 const [editing,setEditing]=useState(false),[creating,setCreating]=useState(false),[form,setForm]=useState<Record<string,string>>({}),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const begin=()=>{setForm({...Object.fromEntries(fields.map(([k])=>[k,String(profile?.[k]??"")])),bio:profile?.bio||"",preferred_role_types:profile?.preferred_role_types||""});setEditing(true);setError("");};
 const submit=async(e:React.FormEvent)=>{e.preventDefault();setBusy(true);setError("");try{const payload=Object.fromEntries(Object.entries(form).map(([k,v])=>[k,v?(k==="graduation_year"?Number(v):v):null]));if(profile)await profiles.update(profile.id,payload);else await profiles.create(payload);setCreating(false);setEditing(false);data.refetch();}catch(e){setError(e instanceof Error?e.message:"Unable to save profile");}finally{setBusy(false);}};
 if(data.loading)return <Spinner/>;if(data.error)return <ErrorState message={data.error} onRetry={data.refetch}/>;
 const formVisible=editing||creating;
 const selectedTypes = (form.preferred_role_types || "").split(",").map(value => value.trim()).filter(Boolean);
 function toggleRoleType(value: string) {
   setForm(current => {
     const types = (current.preferred_role_types || "").split(",").map(type => type.trim()).filter(Boolean);
     return {...current, preferred_role_types: (types.includes(value) ? types.filter(type => type !== value) : [...types, value]).join(", ")};
   });
 }
 return <div className="max-w-5xl mx-auto space-y-6"><div className="flex flex-wrap gap-4 justify-between items-start"><div><p className="text-xs font-semibold uppercase tracking-widest text-blue-700">Career workspace</p><h1 className="text-3xl font-semibold mt-2">Your profile</h1><p className="text-sm text-gray-500 mt-2">Your experience and interests guide opportunity matching.</p></div>{profile&&!formVisible&&<Button onClick={begin}>Edit Profile</Button>}</div>
 {!profile&&!formVisible?<Card><CardContent><h2 className="font-semibold">No profile yet</h2><p className="text-sm text-gray-500 my-3">This is a single-user app. Add your actual details to personalize your workspace.</p><Button onClick={()=>{setForm({});setCreating(true);}}>Create profile</Button></CardContent></Card>:<>
 {profile?.needs_setup&&!formVisible&&<div role="status" className="rounded-xl bg-amber-50 border border-amber-200 p-5"><h2 className="font-semibold text-amber-900">Complete your profile</h2><p className="text-sm text-amber-900 mt-2">Your real identity has not been provided. Previous verification data is preserved privately and is not used as your profile.</p><Button className="mt-3" onClick={begin}>Add your details</Button></div>}
 {formVisible?<Card><CardContent><h2 className="font-semibold mb-5">{profile?"Edit your profile":"Create your profile"}</h2><form onSubmit={submit} className="space-y-5"><div className="grid sm:grid-cols-2 gap-5">{fields.map(([key,label,type])=><label key={key} className="block text-sm font-medium">{label}<input className="w-full mt-2 rounded-lg border border-gray-300 px-3 py-2.5 text-sm" type={type||"text"} placeholder={label} required={key==="name"||key==="email"} value={form[key]||""} onChange={e=>setForm(f=>({...f,[key]:e.target.value}))}/></label>)}</div>
 <fieldset className="space-y-2">
   <legend className="text-sm font-medium">Preferred role types</legend>
   <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
     {Object.entries(OPPORTUNITY_TYPE_LABELS).map(([value, label]) => (
       <label key={value} className="flex items-center gap-2 text-sm">
         <input type="checkbox" checked={selectedTypes.includes(value)} onChange={() => toggleRoleType(value)} />
         {label}
       </label>
     ))}
   </div>
 </fieldset>
 <label className="block text-sm font-medium">About you<textarea placeholder="Describe your interests and experience" value={form.bio||""} onChange={e=>setForm(f=>({...f,bio:e.target.value}))} className="w-full mt-2 border border-gray-300 rounded-lg p-3 min-h-28"/></label>{error&&<p role="alert" className="text-sm text-red-700">{error}</p>}<div className="flex gap-3"><Button type="submit" loading={busy}>{profile?"Save changes":"Create profile"}</Button><Button variant="secondary" disabled={busy} onClick={()=>{setCreating(false);setEditing(false);}}>Cancel</Button></div></form></CardContent></Card>:profile&&<>
 <Card><CardContent><div className="flex gap-4 items-center"><div className="rounded-2xl bg-blue-50 text-blue-700 p-4"><Icon name="user" className="w-8 h-8"/></div><div className="min-w-0"><h2 className="text-xl font-semibold">{profile.name||"Identity not provided"}</h2><p className="text-sm text-gray-500 mt-1 break-all">{profile.email||"Email not provided"}</p><p className="text-sm mt-2">{profile.headline||"Add a short professional headline"}</p></div></div><div className="mt-6 border-t border-gray-100 pt-4"><div className="flex justify-between text-sm mb-2"><span>Profile completion</span><span>{profile.completion??0}%</span></div><progress className="w-full h-2 accent-teal-700" max={100} value={profile.completion??0}/></div></CardContent></Card>
 <div className="grid md:grid-cols-2 gap-5"><Card><CardContent><h2 className="font-semibold mb-5">Education and experience</h2><dl className="space-y-4">{([["degree","Degree"],["institution","Institution"],["graduation_year","Graduation year"],["current_city","Location"],["skills_summary","Skills"]] as const).map(([key,label])=><div key={key}><dt className="text-xs text-gray-500">{label}</dt><dd className="mt-1 text-sm">{profile[key]||"Not provided"}</dd></div>)}</dl></CardContent></Card><Card><CardContent><h2 className="font-semibold mb-5">Professional links</h2><div className="space-y-4">{([["github_url","GitHub"],["linkedin_url","LinkedIn"],["portfolio_url","Portfolio"]] as const).map(([key,label])=><div key={key}><p className="text-xs text-gray-500 mb-1">{label}</p>{profile[key]?<a href={profile[key]!} className="text-sm text-blue-700 underline break-all" target="_blank" rel="noopener noreferrer">{profile[key]}</a>:<p className="text-sm">Not provided</p>}</div>)}</div></CardContent></Card></div>{profile.bio&&<Card><CardContent><h2 className="font-semibold mb-3">About you</h2><p className="text-sm leading-7 text-gray-600 whitespace-pre-wrap">{profile.bio}</p></CardContent></Card>}
 </>}
 </>}
 </div>;
}
export default ProfilePage;
