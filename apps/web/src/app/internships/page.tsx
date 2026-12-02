import { InternshipsPage } from "@/components/InternshipsPage";
export default async function Page({searchParams}: {searchParams: Promise<{group?: string}>}) {
  const {group} = await searchParams;
  return <InternshipsPage initialGroup={group} />;
}
