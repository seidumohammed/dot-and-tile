import { data, Form, Link, redirect, useNavigation, useSearchParams } from "react-router";
import { api, patience } from "../../api.server";
import { Field, FormProblem, Select, TextArea } from "../../components/Field";
import { privatePage } from "../../private";
import { problemsFor, type Result } from "../../staff";
import { staffLoad, staffSend } from "../../staff.server";
import { field } from "../../visit.server";
import type { Route } from "./+types/new-product";

export const meta: Route.MetaFunction = () => privatePage("Add a product, staff area");

export const loader = ({ request }: Route.LoaderArgs) =>
  staffLoad(request, (headers) => api.GET("/api/staff/product-help", { headers, ...patience() }));

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const typed = Object.fromEntries(
    ["kind", "pattern", "name", "category", "description", "details"].map((name) => [
      name,
      field(form, name),
    ]),
  ) as Record<"kind" | "pattern" | "name" | "category" | "description" | "details", string>;
  const { kind, pattern, ...words } = typed;
  if (field(form, "intent") === "kind") {
    const answer = await staffSend(request, (headers) =>
      api.POST("/api/staff/kinds", { body: words, headers, ...patience() }),
    );
    if (answer.ok) return redirect(`/staff/products/new?kind=${answer.body.slug}`);
    return refused("kind", answer, typed);
  }
  const answer = await staffSend(request, (headers) =>
    api.POST("/api/staff/products", { body: { kind, pattern }, headers, ...patience() }),
  );
  if (answer.ok) return redirect(`/staff/products/${answer.body.slug}`);
  return refused("product", answer, typed);
}

type Refusal = { status: number; problems: Record<string, string> };

const refused = <T,>(of: string, { status, problems }: Refusal, typed: T) =>
  data({ of, problems, typed } satisfies Result & { typed: T }, { status });

export default function NewProduct({ loaderData, actionData }: Route.ComponentProps) {
  const { kinds, patterns, categories } = loaderData;
  const chosen = useSearchParams()[0].get("kind") ?? "";
  const busy = useNavigation().formMethod === "POST";
  const typed = actionData?.typed;
  const product = problemsFor(actionData, "product");
  const kind = problemsFor(actionData, "kind");
  return (
    <div className="page narrow">
      <p className="crumb">
        <Link to="/staff/products">Products</Link>
      </p>
      <h1>Add a product</h1>
      <p className="lead">
        It starts hidden. If we make the item already, its sizes and prices are copied.
      </p>
      <Form method="post" className="form" key={chosen} noValidate>
        <FormProblem>{product.form}</FormProblem>
        <Select
          name="kind"
          label="Item"
          empty="Choose an item"
          choices={kinds}
          start={typed?.kind || chosen}
          problem={product.kind}
        />
        <Select
          name="pattern"
          label="Pattern"
          empty="Choose a pattern"
          choices={patterns}
          start={typed?.pattern}
          problem={product.pattern}
        />
        <button className="button" type="submit" name="intent" value="product" disabled={busy}>
          Add the product
        </button>
      </Form>
      <details className="after" open={actionData?.of === "kind"}>
        <summary>The item is not in the list</summary>
        <Form method="post" className="form" noValidate>
          <FormProblem>{kind.form}</FormProblem>
          <Field
            name="name"
            label="Name of the item"
            hint="One of them, such as Tea towel."
            autoComplete="off"
            defaultValue={typed?.name}
            problem={kind.name}
          />
          <Select
            name="category"
            label="Part of the shop"
            empty="Choose a part"
            choices={categories}
            start={typed?.category}
            problem={kind.category}
          />
          <TextArea
            name="description"
            label="Description"
            start={typed?.description}
            problem={kind.description}
          />
          <TextArea
            name="details"
            label="Material and care"
            start={typed?.details}
            problem={kind.details}
          />
          <button className="button" type="submit" name="intent" value="kind" disabled={busy}>
            Add the item
          </button>
        </Form>
      </details>
    </div>
  );
}
