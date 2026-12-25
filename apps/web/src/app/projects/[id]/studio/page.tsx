import { StudioEntry } from "@/features/studio/dashboard";

export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <StudioEntry key={id} id={id} />;
}
