import { LaunchpadView } from "@/components/LaunchpadView";
import {
  fetchLaunchpadState,
  submitOnboardingRecommend,
} from "@/server/controlPlaneClient";
import { resolveServerPageContext } from "@/server/packLoader";

export const dynamic = "force-dynamic";

export default async function LaunchpadPage() {
  const ctx = await resolveServerPageContext({ forLaunchpad: true });
  const [initialState, initialOnboardingPlan] = await Promise.all([
    fetchLaunchpadState(ctx),
    submitOnboardingRecommend(
      {
        store_stage: "LAUNCHING_0_TO_1",
        business_model: "CONSUMABLE_REPEAT",
        autonomy_preference: "HUMAN_APPROVAL_FIRST",
      },
      ctx,
    ),
  ]);
  return (
    <LaunchpadView
      initialState={initialState}
      initialOnboardingPlan={initialOnboardingPlan}
    />
  );
}
