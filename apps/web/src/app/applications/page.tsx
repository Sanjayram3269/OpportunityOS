import Applications from "@/components/ApplicationsWorkspace";

export default async function Page({ searchParams }: { searchParams: Promise<{ opportunity?: string | string[] }> }) {
  const { opportunity } = await searchParams;
  return <Applications opportunity={typeof opportunity === "string" && /^\d+$/.test(opportunity) ? opportunity : ""} />;
}
