import RelationshipWorkspace from "@/components/RelationshipWorkspace";

export default async function Page({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const id = (key: string) => { const value = params[key]; return typeof value === "string" && /^\d+$/.test(value) && Number.isSafeInteger(Number(value)) ? Number(value) : 0; };
  return <RelationshipWorkspace key={JSON.stringify(params)} companyId={id("company")} contactId={id("contact")}
    messageId={id("message")} opportunityId={id("opportunity")} />;
}
