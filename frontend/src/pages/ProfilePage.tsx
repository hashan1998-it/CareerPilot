import { useEffect, useState } from "react";
import { useBlocker } from "react-router";
import { getPreferences, getProfile } from "../api";
import { Confirm } from "../components/form";
import { Loaded, PageHeader } from "../components/page";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import { useLoad } from "../useLoad";
import { PreferencesForm } from "./profile/PreferencesForm";
import { ProfileForm } from "./profile/ProfileForm";

export function ProfilePage() {
  const [profile, retryProfile] = useLoad(getProfile);
  const [preferences, retryPreferences] = useLoad(getPreferences);
  const [profileDirty, setProfileDirty] = useState(false);
  const [preferencesDirty, setPreferencesDirty] = useState(false);
  const dirty = profileDirty || preferencesDirty;

  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname,
  );

  // Closing or reloading the browser tab.
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  return (
    <>
      <PageHeader
        title="Profile"
        description="CareerPilot uses only the facts you confirm here. They are stored on this PC."
      />
      <Tabs defaultValue="profile">
        <TabsList>
          <TabsTrigger value="profile">Your details</TabsTrigger>
          <TabsTrigger value="preferences">Job preferences</TabsTrigger>
        </TabsList>
        {/* Both stay on the page so that switching tabs does not lose unsaved changes. */}
        <TabsContent value="profile" forceMount className="mt-4 data-[state=inactive]:hidden">
          <Loaded state={profile} retry={retryProfile}>
            {(data) => <ProfileForm initial={data} onDirtyChange={setProfileDirty} />}
          </Loaded>
        </TabsContent>
        <TabsContent value="preferences" forceMount className="mt-4 data-[state=inactive]:hidden">
          <Loaded state={preferences} retry={retryPreferences}>
            {(data) => <PreferencesForm initial={data} onDirtyChange={setPreferencesDirty} />}
          </Loaded>
        </TabsContent>
      </Tabs>
      <Confirm
        question={
          blocker.state === "blocked"
            ? {
                title: "Leave without saving?",
                text: "Your unsaved changes will be lost.",
                confirm: "Leave",
                cancel: "Stay here",
                onConfirm: () => blocker.proceed(),
                onCancel: () => blocker.reset(),
              }
            : null
        }
        close={() => undefined}
      />
    </>
  );
}
