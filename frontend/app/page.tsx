import { UserButton } from "@clerk/nextjs";
import { Suspense } from "react";

import { WhoAmI } from "@/components/who-am-i";

export default function Home() {
  return (
    <div className="flex flex-1 flex-col">
      <header className="flex items-center justify-between border-b px-6 py-4">
        <h1 className="text-lg font-semibold">Personal Librarian</h1>
        <Suspense>
          <UserButton />
        </Suspense>
      </header>
      <main className="flex-1 p-6">
        <Suspense>
          <WhoAmI />
        </Suspense>
      </main>
    </div>
  );
}
