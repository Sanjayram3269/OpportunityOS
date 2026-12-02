import ApplicationPacket from "@/components/ApplicationPacket";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ApplicationPacket id={id} />;
}
