// Compile time only. Never imported by the application.
import fixture from "../../../../packages/contracts/dev-fixture.json";
import type {
  Failure,
  Handoff,
  RevisionDraft,
  RevisionInput,
  Job,
  Project,
  ProjectUpdate,
} from "./platform";
type Matches<T, Expected extends T> = Expected;
export type FixtureCheck = Matches<
  {
    Failure: Failure;
    Handoff: Handoff;
    RevisionInput: {
      parent_id: RevisionInput["parent_id"];
      draft: Omit<RevisionInput["draft"], "format" | "asset_ids"> & {
        format: string;
        asset_ids: string[];
      };
    };
    RevisionDraft: Omit<RevisionDraft, "format"> & { format: string };
    JobView: Pick<Job, "id" | "project_id"> & {
      status: string;
      operation: string;
    };
    ProjectView: Omit<Project, "mode" | "status"> & {
      mode: string;
      status: string;
    };
    ProjectUpdate: ProjectUpdate;
    ProjectInput: Pick<Project, "title" | "language"> & { mode: string };
  },
  typeof fixture
>;
