import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import AgentPlanPanel from "./AgentPlanPanel.jsx";

const plan = [{ id: "save", description: "Save the report", tool: "write_text_file", arguments: { path: "report.md", content: "done" } }];

describe("agent plan approval", () => {
  it("requires approval, then runs the approved action", async () => {
    const api = {
      executeTool: vi.fn()
        .mockResolvedValueOnce({ status: "approval_required", approval_id: 7 })
        .mockResolvedValueOnce({ status: "completed", tool: "write_text_file", result: "report.md" }),
      decideApproval: vi.fn().mockResolvedValue({ status: "approved" }),
    };
    render(<AgentPlanPanel plan={plan} api={api} />);

    fireEvent.click(screen.getByRole("button", { name: "Run: Save the report" }));
    expect(await screen.findByRole("group", { name: "Approval required" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));

    await waitFor(() => expect(api.executeTool).toHaveBeenCalledTimes(2));
    expect(api.decideApproval).toHaveBeenCalledWith(7, "approved");
    expect(api.executeTool).toHaveBeenLastCalledWith("write_text_file", plan[0].arguments, 7);
    expect(await screen.findByRole("status")).toHaveTextContent("Completed: write_text_file");
  });

  it("does not run an action after rejection", async () => {
    const api = {
      executeTool: vi.fn().mockResolvedValue({ status: "approval_required", approval_id: 9 }),
      decideApproval: vi.fn().mockResolvedValue({ status: "rejected" }),
    };
    render(<AgentPlanPanel plan={plan} api={api} />);

    fireEvent.click(screen.getByRole("button", { name: "Run: Save the report" }));
    fireEvent.click(await screen.findByRole("button", { name: "Reject" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Action rejected.");
    expect(api.executeTool).toHaveBeenCalledTimes(1);
    expect(api.decideApproval).toHaveBeenCalledWith(9, "rejected");
  });
});
