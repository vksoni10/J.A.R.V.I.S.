import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ResourceWarning from "./ResourceWarning.jsx";

describe("resource warning", () => {
  it("only appears when memory use reaches the warning threshold", () => {
    const { rerender } = render(<ResourceWarning status={{ warning: false }} />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    rerender(<ResourceWarning status={{ warning: true, used_percent: 85, available_bytes: 2 ** 30 }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Memory use is high (85%)");
    expect(screen.getByRole("status")).toHaveTextContent("1.0 GB RAM remains");
  });
});
