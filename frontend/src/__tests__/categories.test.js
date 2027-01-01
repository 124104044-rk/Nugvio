/** The category list exists in the frontend and the backend. They must not drift apart. */
import fs from "fs";
import path from "path";
import { EXPENSE_CATEGORIES } from "@/lib/categories";

test("frontend and backend use the same expense categories", () => {
  const py = fs.readFileSync(path.join(__dirname, "../../../backend/finance.py"), "utf8");
  const list = /^CATEGORIES = (\[[^\]]*\])/m.exec(py)[1];
  expect(EXPENSE_CATEGORIES).toEqual(JSON.parse(list));
});
