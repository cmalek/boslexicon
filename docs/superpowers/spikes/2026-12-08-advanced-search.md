# Spike: bosworthtoller.com advanced-search request shape

Date: 2026-12-08. Fixtures: `/tmp/bt-unc-resolve/spike/` (not committed).

## Step 1: cached form fields (`/tmp/bt-unc-resolve/advanced-search.html`, not re-fetched)

The `<form>` has no `action` and no `method`; the `window.__NUXT__` payload on this
page is the empty/default state (`data:[{}]`, `routePath:"/search/advanced"`, no
`axios` key in `config`). Submission is entirely client-side (Vue), confirmed in
Step 2 below.

- Row 0 type `<select>`: `id="search-field-0" name="search-field-0"`, values include
  `examples` ("Examples") and `fulltext` ("Fulltext").
- Row 1 type `<select>`: `id="search-field-1" name="search-field-1"`, same option values.
- Condition `<select>` (join between row 0 and row 1): `id="search-condition-1"
  name="search-field-1"`, default-selected `value="and"`.
- **The row-1 type select and the condition select share the literal attribute
  `name="search-field-1"`.** This is real markup (confirmed again in the page's own
  Vue template source, Step 2), not a misread. It is **not** used by the actual
  submit code — see Step 2.
- The free-text word `<input type="text" value="">` elements (one per row) have **no
  `name` attribute** in the cached HTML.

## Step 2: submit URL and parameters

Budget used: 3 requests, each preceded by a 6s wait, UA
`Mozilla/5.0 (wyrdcraeft research; polite crawl)`, host `bosworthtoller.com` (non-www),
`curl --connect-timeout 20 --max-time 90`, no `-L`. No redirects were encountered on
any request (all direct HTTP 200).

1. `GET https://bosworthtoller.com/_nuxt/a6147ea.js` (first script tag on the cached
   page, the webpack runtime) → HTTP 200, 2446 bytes. Contains the chunk-id-to-filename
   map:
   ```
   {2:"12a3866",3:"e628319",4:"98366b0",5:"d39341c",6:"f99f5dd",7:"2d41548",8:"95b37d9",9:"b1570b7",12:"b7d2edc"}
   ```
   Chunk id `7` (the chunk holding module `221`, the `search-advanced` route's page
   component, per the router config `{path:"/search/advanced",
   component:...r.e(7).then(r.bind(null,221))..., name:"search-advanced"}`) maps to
   `2d41548`, i.e. `/_nuxt/2d41548.js` — which is already one of the five scripts named
   on the cached page. No probing of `6025d55.js` / `86468bf.js` was needed.
2. `GET https://bosworthtoller.com/_nuxt/2d41548.js` → HTTP 200, 22411 bytes. Saved to
   `/tmp/bt-unc-resolve/spike/2d41548.js`. Contains module `221`,
   `name:"PageSearchAdvanced"`.

### The real request (quoted from `2d41548.js`, module 221)

The component's `search` data model (defaults shown):
```js
search:{minFields:1,fields:[{query:"",field:"headword",is_regex:!1},
  {query:"",field:"headword",condition:"and",is_regex:!1}],
  wordclass:{include:[],exclude:[]},gender:{include:[],exclude:[]},
  subcategory:{include:[],exclude:[]},volume:null}
```
Field 0 has `{query, field, is_regex}`; field 1+ additionally has `condition`
(`and`/`or`/`not`, from the `conditions` map). `field` is one of the
`searchableFields` keys: `headword`, `variants`, `definition`,
`definitionAndTranslations`, `examples`, `grammar`, `fulltext`, `references`.

The submit handlers:
```js
updateSearchResults:function(){
  var e=encodeURI("/search/advanced?q="+JSON.stringify(this.search).replace("+","%2B"));
  this.totalSearchFields=this.search.fields.length,this.$router.push(e)
}
requestSearchData:function(e){ ... this.$axios.post(r).then(...) ... }
// r defaults to "/search/advanced?q="+JSON.stringify(e).replace("+","%2B")
requestFirstData:function(){ ... this.$axios.post(this.$route.fullPath).then(...) ... }
```
The axios instance's `baseURL` (from the shared commons chunk, `95a45d6.js`):
```js
var r=t.$config&&t.$config.axios||{},n=r.browserBaseURL||r.baseURL||"/dictionary/api";
```
The cached page's `window.__NUXT__.config` has no `axios` key, so `n` resolves to the
fallback `"/dictionary/api"`.

**Method:** `POST`, no request body (axios `.post(url)` called with no second
argument).

**URL template:**
```
https://bosworthtoller.com/dictionary/api/search/advanced?q=<encodeURI(JSON.stringify(search)).replace_first("+","%2B")>
```

**Parameter:** a single query-string parameter, `q`, whose value is the JSON object
above, `encodeURI`-encoded (not `encodeURIComponent`; `encodeURI` does not escape
`:,/?&=` etc., but does escape `{ } [ ] "` and non-ASCII letters as UTF-8
percent-escapes), followed by one non-global `.replace("+","%2B")`.

**The `name="search-field-1"` collision is confirmed real in the Vue template source
too** (`attrs:{id:"search-condition-"+r,name:"search-field-"+r}` for the condition
select, and `attrs:{id:"search-field-"+r,name:"search-field-"+r}` for the row's type
select — both literally built from the same `r` loop index). The submit code above
does **not** read these DOM `name` attributes at all; it serializes `this.search`
directly to JSON. The collision is markup only and plays no part in the request
shape.

## Step 3: one search

Query: words `mínum` and `fæder`, both as `field:"examples"` rows, joined by
`condition:"and"`.

```json
{"minFields":1,"fields":[{"query":"mínum","field":"examples","is_regex":false},{"query":"fæder","field":"examples","condition":"and","is_regex":false}],"wordclass":{"include":[],"exclude":[]},"gender":{"include":[],"exclude":[]},"subcategory":{"include":[],"exclude":[]},"volume":null}
```

Request sent (after a 6s wait):
```
POST https://bosworthtoller.com/dictionary/api/search/advanced?q=%7B%22minFields%22:1,%22fields%22:%5B%7B%22query%22:%22m%C3%ADnum%22,%22field%22:%22examples%22,%22is_regex%22:false%7D,%7B%22query%22:%22f%C3%A6der%22,%22field%22:%22examples%22,%22condition%22:%22and%22,%22is_regex%22:false%7D%5D,%22wordclass%22:%7B%22include%22:%5B%5D,%22exclude%22:%5B%5D%7D,%22gender%22:%7B%22include%22:%5B%5D,%22exclude%22:%5B%5D%7D,%22subcategory%22:%7B%22include%22:%5B%5D,%22exclude%22:%5B%5D%7D,%22volume%22:null%7D
```
`Accept: application/json, text/plain, */*` header sent (no other headers beyond UA).

**Response:** HTTP 200, `Content-Type: application/json`, `X-Powered-By: PHP/7.3.33`,
571395 bytes. Saved to `/tmp/bt-unc-resolve/spike/search.html`. A Laravel-style
paginator: `{current_page, data:[...], first_page_url, from, last_page,
last_page_url, next_page_url, path, per_page, prev_page_url, to, total}`;
`total: 54`, `last_page: 3`, `per_page: 20`.

**How a matching result is recognized:** each item in `data[]` has a `search` field
(and a `search_short` field, identical in this case) — flattened plain text of the
whole entry. A result "contains both query words" when that `search` string contains
both literal substrings `mínum` and `fæder`. (`body`, the raw per-sense XML, also
works for this but `search` is the simplest single string to substring-match.)

## Step 4: one entry page

`data[0]` (id `465`, `normalized:"æftergenga"`) has `search` containing both
`mínum` (`"...ne mínum æftergengum ne noceas..."`) and `fæder`
(`"...bebyrgedum fæder one who is born..."`).

**URL rule for a later task:** the search record's numeric `id` field (`465`),
zero-padded to 6 digits, is the entry path — `/000465`. That is the URL this spike
fetched. The `id` field itself is the source of that number; `child_entries` is not.

The same `/000465` path also turns up as an `href` elsewhere in this search
record, but **not inside `data[0].body`** — `data[0].body` (the raw per-sense XML
for `æfter-genga` itself) does not contain that href at all. It is inside
`data[0].child_entries[0].see` (the `see` field of the linked suffix entry
`-genga`, id `49045`), in a "Similar entries" list: `<a href="/000465"
data-id="000465" role="vue-link">æfter-genga</a>`. (The entry page itself also
exposes an *unpadded* form, `/464`, on its prev/next navigation links — only the
`id`-derived, zero-padded form was used to fetch the entry here.)

```
GET https://bosworthtoller.com/000465
```

**Response:** HTTP 200, `Content-Type: text/html; charset=utf-8`, 180916 bytes. Saved
to `/tmp/bt-unc-resolve/spike/entry.html`. Canonical URL per `og:url` meta:
`https://bosworthtoller.com/000465`.

## Step 5: the three copies on the entry page

All three regions are present on `/tmp/bt-unc-resolve/spike/entry.html`, and all
three independently contain both `mínum` and `fæder`:

1. **Entry preview** — the raw per-sense body XML embedded in the page's own
   `window.__NUXT__` SSR-state `<script>`, under the `body:"..."` key (this is the
   pre-render JSON copy Nuxt hydrates from; it is textually distinct from, and
   located much earlier in the file than, the rendered DOM in region 2). The literal
   string `body:"` occurs **twice** in that `<script>` block on this saved page,
   because a related entry is embedded later in the same payload (the `-genga`
   suffix entry's own `body`, which renders to an empty `<section
   class="btd--entry-sense" data-num="I."/>`). The entry's own preview is the
   **first** `body:"`, reached via `data[0].content.body` — the `content` object
   whose `orthographic` is `"æfter-genga"` — not the later `body:"` that belongs to
   the embedded `-genga` headword. Marker: the key `body:"` inside
   `window.__NUXT__=(function(...){return {layout:"dictionary",data:[{content:{id:...`,
   **first occurrence only**. Example (truncated):
   `body:"\u003C?xml version=\"1.0\"?\u003E...\u003Csection class=\"btd--entr...`.
   No literal text "Entry preview" appears anywhere on the saved page; this label is
   carried over from prior-session terminology (see memory topic
   `bosworthtoller-payload-structure` / `boslexicon-review-command`) for this specific
   region, and is recorded here so Task 7 uses the same region, not a guess.
2. **Examples body** — the rendered DOM inside `<section class="btd--entry-body">`,
   specifically `<li class="btd--entry-sense-example">` elements (each with a
   `<p class="original ... lang="oen">` Old English citation and a
   `<p class="translation ...">`). Marker: class `btd--entry-sense-example`.
3. **Search snippet** — the `search:"..."` key in the same `window.__NUXT__` script
   block as region 1 (a flattened, tag-free plain-text string, same content source as
   the `search`/`search_short` fields seen on the search-results JSON in Step 3, but
   this is the entry page's own copy — the search-results page is not one of these
   three copies). Marker: `search:"`.

All three regions were found and all three agree for this fixture, so this note does
**not** start with `STOP`.

## Files

- `/tmp/bt-unc-resolve/spike/a6147ea.js` — webpack runtime, not committed.
- `/tmp/bt-unc-resolve/spike/2d41548.js` — `PageSearchAdvanced` component (chunk 7),
  not committed.
- `/tmp/bt-unc-resolve/spike/95a45d6.js` — webpack commons chunk (router config,
  axios setup, simple-search widget), fetched while locating the above, not
  committed.
- `/tmp/bt-unc-resolve/spike/search.html` — the one search response (JSON), not
  committed.
- `/tmp/bt-unc-resolve/spike/entry.html` — the one entry page, not committed.
