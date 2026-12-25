import { data, Form, Link, useNavigation } from "react-router";
import { api, patience } from "../../api.server";
import { Field, FormProblem, Select, TextArea } from "../../components/Field";
import { Picture } from "../../components/Picture";
import { cedis, plainPrice, toPesewas } from "../../money";
import { privatePage } from "../../private";
import { problemsFor, type Result } from "../../staff";
import { readBigForm, sendPicture, staffLoad, staffSend } from "../../staff.server";
import { field, type Keys } from "../../visit.server";
import type { Route } from "./+types/product";

export const meta: Route.MetaFunction = ({ loaderData }) =>
  privatePage(`${loaderData?.name ?? "Product"}, staff area`);

export const loader = ({ request, params }: Route.LoaderArgs) =>
  staffLoad(request, (headers) =>
    api.GET("/api/staff/products/{slug}", {
      params: { path: { slug: params.slug } },
      headers,
      ...patience(),
    }),
  );

/** Zero is refused by the API, with words that explain what a price looks like. */
const priceIn = (form: FormData) => toPesewas(field(form, "price")) ?? 0;

export async function action({ request, params }: Route.ActionArgs) {
  const form = await readBigForm(request);
  if (!form) {
    const problems = { picture: "Choose a file of 10 MB or less." };
    return data<Result>({ of: "picture", problems }, { status: 413 });
  }
  // A button may carry the thing it is about, as in "price MUG-NIGHT-BUS-300ML".
  const of = field(form, "intent");
  const [intent = "", about = ""] = of.split(" ", 2);
  const { slug } = params;
  const inSlug = { params: { path: { slug } } };
  const inSku = { params: { path: { sku: about } } };
  const inPicture = { params: { path: { picture_id: Number(about) || 0 } } };

  const change = (headers: Keys) => {
    const rest = { headers, ...patience() };
    switch (intent) {
      case "show":
      case "hide":
        return api.PUT("/api/staff/products/{slug}/listed", {
          ...inSlug,
          body: { is_listed: intent === "show" },
          ...rest,
        });
      case "words":
        return api.PUT("/api/staff/products/{slug}/words", {
          ...inSlug,
          body: { description: field(form, "description"), details: field(form, "details") },
          ...rest,
        });
      case "version":
        return api.POST("/api/staff/products/{slug}/versions", {
          ...inSlug,
          body: { size: field(form, "size"), colour: field(form, "colour"), price: priceIn(form) },
          ...rest,
        });
      case "price":
        return api.PUT("/api/staff/versions/{sku}/price", {
          ...inSku,
          body: { price: priceIn(form), seen: Number(field(form, "seen")) || 0 },
          ...rest,
        });
      case "remove-version":
        return api.DELETE("/api/staff/versions/{sku}", { ...inSku, ...rest });
      case "picture": {
        const file = form.get("picture");
        return sendPicture(
          headers,
          slug,
          { alt: field(form, "alt").slice(0, 300), colour: field(form, "colour") },
          file instanceof Blob ? file : new Blob(),
        );
      }
      case "first":
        return api.PUT("/api/staff/pictures/{picture_id}/first", { ...inPicture, ...rest });
      case "remove-picture":
        return api.DELETE("/api/staff/pictures/{picture_id}", { ...inPicture, ...rest });
      default:
        throw data(null, { status: 400 });
    }
  };
  // Each call has its own type, and only whether it worked matters here.
  const answer = await staffSend<unknown>(request, change);
  const result: Result = answer.ok ? { of, done: DONE[intent] } : { of, problems: answer.problems };
  return data(result, { status: answer.ok ? 200 : answer.status });
}

const DONE: Record<string, string> = {
  show: "It is in the shop now.",
  hide: "It is hidden from the shop now.",
  words: "The words are saved.",
  version: "The size is added. Its stock starts at 0.",
  price: "The price is saved. Orders placed before keep the old one.",
  "remove-version": "The size is removed.",
  picture: "The picture is added.",
  first: "That picture is first now.",
  "remove-picture": "The picture is removed.",
};

export default function StaffProduct({ loaderData: product, actionData }: Route.ComponentProps) {
  const { versions, pictures, colours } = product;
  const busy = useNavigation().formMethod === "POST";
  const problems = (of: string) => problemsFor(actionData, of);
  const listing = product.is_listed ? "hide" : "show";
  const words = problems("words");
  const version = problems("version");
  const picture = problems("picture");
  // A saved form starts again, and a refused one keeps what was typed.
  const fresh = (of: string, count: number) => `${of} ${count}`;
  const problem = actionData?.problems?.form;

  return (
    <div className="page">
      <p className="crumb">
        <Link to="/staff/products">Products</Link>
      </p>
      <div className="staff-top">
        <div>
          <h1>{product.name}</h1>
          <p className="lead">
            {product.is_listed ? (
              <Link to={`/products/${product.slug}`}>See it in the shop</Link>
            ) : (
              "Hidden from the shop"
            )}
          </p>
        </div>
        <Form method="post" preventScrollReset>
          <button
            className={product.is_listed ? "button button-quiet" : "button"}
            type="submit"
            name="intent"
            value={listing}
            disabled={busy}
          >
            {product.is_listed ? "Hide it from the shop" : "Put it in the shop"}
          </button>
        </Form>
      </div>
      <p className="done" role="status">
        {actionData?.done}
      </p>
      <FormProblem>{problem}</FormProblem>

      <div className="work">
        <div>
          <section aria-labelledby="versions">
            <h2 id="versions">Sizes and prices</h2>
            {versions.length === 0 && <p className="after">Add the first size below.</p>}
            <ul className="rows">
              {versions.map((one) => {
                const name = [one.size, one.colour].filter(Boolean).join(", ");
                const wrong = problems(`price ${one.sku}`).price;
                return (
                  <li key={one.sku}>
                    <div>
                      {name}
                      <p className="note">
                        <Link to={`/staff/stock/${one.sku}`}>
                          {one.on_hand} in stock<span className="unseen"> of {name}</span>
                        </Link>
                      </p>
                    </div>
                    <Form method="post" preventScrollReset key={one.price}>
                      <input type="hidden" name="seen" value={one.price} />
                      <input
                        name="price"
                        aria-label={`Price of ${name} in cedis, now ${cedis(one.price)}`}
                        aria-invalid={wrong ? true : undefined}
                        aria-describedby={wrong ? `wrong-${one.sku}` : undefined}
                        inputMode="decimal"
                        autoComplete="off"
                        defaultValue={plainPrice(one.price)}
                      />
                      <button
                        className="plain-button"
                        type="submit"
                        name="intent"
                        value={`price ${one.sku}`}
                        disabled={busy}
                      >
                        Save<span className="unseen"> the price of {name}</span>
                      </button>
                      {one.can_remove && (
                        <button
                          className="plain-button"
                          type="submit"
                          name="intent"
                          value={`remove-version ${one.sku}`}
                          disabled={busy}
                        >
                          Remove<span className="unseen"> {name}</span>
                        </button>
                      )}
                    </Form>
                    {wrong && (
                      <p className="problem" id={`wrong-${one.sku}`}>
                        {wrong}
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>

          <section aria-labelledby="pictures">
            <h2 id="pictures">Pictures</h2>
            <p className="note">The first one is shown in lists.</p>
            <ul className="shots">
              {pictures.map((one, i) => (
                <li key={one.id}>
                  <Picture name={one.name} alt={one.alt} sizes="12rem" />
                  <p className="note">{one.colour ? `${one.colour}. ${one.alt}` : one.alt}</p>
                  <Form method="post" className="line-tools" preventScrollReset>
                    {i > 0 && (
                      <button
                        className="plain-button"
                        type="submit"
                        name="intent"
                        value={`first ${one.id}`}
                        disabled={busy}
                      >
                        Show first<span className="unseen">: {one.alt}</span>
                      </button>
                    )}
                    <button
                      className="plain-button"
                      type="submit"
                      name="intent"
                      value={`remove-picture ${one.id}`}
                      disabled={busy}
                    >
                      Remove<span className="unseen">: {one.alt}</span>
                    </button>
                  </Form>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="words">
            <h2 id="words">Words</h2>
            {product.shared_with > 0 && (
              <p className="note">
                Every {product.kind} has the same words, so this also changes{" "}
                {product.shared_with === 1 ? "1 other product" : `${product.shared_with} others`}.
              </p>
            )}
            <Form method="post" className="form" preventScrollReset noValidate>
              <TextArea
                name="description"
                label="Description"
                start={product.description}
                problem={words.description}
              />
              <TextArea
                name="details"
                label="Material and care"
                start={product.details}
                problem={words.details}
              />
              <div>
                <button className="button" type="submit" name="intent" value="words" disabled={busy}>
                  Save the words
                </button>
              </div>
            </Form>
          </section>
        </div>

        <div>
          <section aria-labelledby="add-picture">
            <h2 id="add-picture">Add a picture</h2>
            <Form
              method="post"
              encType="multipart/form-data"
              className="form"
              key={fresh("picture", pictures.length)}
              preventScrollReset
              noValidate
            >
              <Field
                name="picture"
                label="File"
                hint="JPEG, PNG or WebP, 10 MB at most. The middle is cut to a square."
                type="file"
                accept="image/jpeg,image/png,image/webp"
                problem={picture.picture}
              />
              <Field
                name="alt"
                label="What does it show?"
                hint="Read aloud to people who cannot see it."
                autoComplete="off"
                problem={picture.alt}
              />
              <Select
                name="colour"
                id="picture-colour"
                label="Colour (optional)"
                empty="Any colour"
                choices={colours}
                problem={picture.colour}
              />
              <button className="button" type="submit" name="intent" value="picture" disabled={busy}>
                {busy ? "Working…" : "Add the picture"}
              </button>
            </Form>
          </section>

          <section aria-labelledby="add-size">
            <h2 id="add-size">Add a size</h2>
            <Form
              method="post"
              className="form"
              key={fresh("version", versions.length)}
              preventScrollReset
              noValidate
            >
              <Field
                name="size"
                label="Size"
                hint="Such as M or 300 ml."
                autoComplete="off"
                problem={version.size}
              />
              <Select
                name="colour"
                id="size-colour"
                label="Colour (optional)"
                empty="No colour"
                choices={colours}
                problem={version.colour}
              />
              <Field
                name="price"
                id="new-price"
                label="Price in cedis"
                inputMode="decimal"
                autoComplete="off"
                problem={version.price}
              />
              <button className="button" type="submit" name="intent" value="version" disabled={busy}>
                Add the size
              </button>
            </Form>
          </section>
        </div>
      </div>
    </div>
  );
}
