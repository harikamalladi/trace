"""Draft builder for eval/questions.json: turns text anchors into exact gold line ranges."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "target_repos"
REPO_FILES = {
    "click": "src/click/",
    "markupsafe": "src/markupsafe/",
    "fastapi": "fastapi/",
}


def find(repo, rel, text, after=1):
    lines = (ROOT / repo / rel).read_text().splitlines()
    for i in range(after - 1, len(lines)):
        # "=text" means the stripped line must equal text exactly
        if (lines[i].strip() == text[1:]) if text.startswith("=") else (text in lines[i]):
            return i + 1
    sys.exit(f"ANCHOR NOT FOUND: {repo}/{rel} after line {after}: {text!r}")


def gold(repo, rel, start_text, end_text=None, after=1, end_offset=0):
    start = find(repo, rel, start_text, after)
    end = find(repo, rel, end_text, start) + end_offset if end_text else start
    return {"file": rel, "start": start, "end": end}


Q = []


def q(repo, qtype, question, golds, reference):
    Q.append({
        "id": f"{repo}-{sum(1 for x in Q if x['repo'] == repo) + 1:02d}",
        "repo": repo, "type": qtype, "question": question,
        "gold": golds, "reference_answer": reference,
    })


# ---------------- click ----------------
U, T, TY, C, D, G = ("src/click/utils.py", "src/click/termui.py", "src/click/types.py",
                     "src/click/core.py", "src/click/decorators.py", "src/click/globals.py")
q("click", "lookup", "How does click.echo handle a message that is bytes instead of text?",
  [gold("click", U, "if isinstance(out, (bytes, bytearray)):", "binary_file.flush()", end_offset=1)],
  "If the message is bytes or bytearray, echo looks up the underlying binary stream with _find_binary_writer, flushes the text stream, writes the bytes directly to the binary stream and flushes it.")
q("click", "lookup", "When does click.echo strip ANSI color codes from what it prints?",
  [gold("click", U, "elif should_strip_ansi(file, resolve_color_default(color)):", "out = strip_ansi(out)")],
  "When should_strip_ansi(file, resolve_color_default(color)) is true, for example when output goes to a file rather than a terminal and color isn't forced on, echo removes the ANSI codes with strip_ansi before writing.")
q("click", "lookup", "What answers does click.confirm accept, and what happens when the input is invalid?",
  [gold("click", T, 'if value in ("y", "yes"):', "continue")],
  "'y' or 'yes' gives True, 'n' or 'no' gives False, and an empty answer gives the default if one is set. Anything else prints 'Error: invalid input' and asks again.")
q("click", "lookup", "In click.confirm, what happens when abort=True and the user answers no?",
  [gold("click", T, "if abort and not rv:", "raise Abort()", after=find("click", T, "def confirm("))],
  "confirm raises Abort, which stops the program, instead of returning False.")
q("click", "lookup", "How does a click IntRange or FloatRange with clamp=True handle a value outside the range?",
  [gold("click", TY, "if self.clamp:", "return self._clamp(max, -1, self.max_open)")],
  "With clamp enabled, a value below the minimum is replaced using _clamp(min, 1, min_open) and a value above the maximum using _clamp(max, -1, max_open), instead of failing. Without clamp, the value fails with an 'is not in the range' error.")
q("click", "lookup", "What does click's Context.exit do before the program exits?",
  [gold("click", C, "self.close()", "raise Exit(code)", after=find("click", C, "def exit(self, code: int = 0)"))],
  "It calls self.close(), which runs the callbacks registered with call_on_close and closes resources from with_resource, and then raises Exit with the given exit code.")
q("click", "multi", "When does click raise MissingParameter for a parameter?",
  [gold("click", C, "if self.required and self.value_is_missing(value):", "raise MissingParameter(ctx=ctx, param=self)"),
   gold("click", C, "if value is UNSET:", "return False", after=find("click", C, "def value_is_missing("))],
  "In Parameter.process_value, after type casting, if the parameter is required and value_is_missing returns true it raises MissingParameter. A value counts as missing if it is UNSET, or if it is an empty tuple for a parameter that takes several values (nargs != 1 or multiple).")
q("click", "multi", "How does the @click.option decorator attach an option to a command?",
  [gold("click", D, "def decorator(f: FC) -> FC:", "return f", after=find("click", D, "def option(")),
   gold("click", D, "def _param_memo(", "f.__click_params__.append(param)")],
  "option() creates an Option (or the given cls) from the declarations and keyword arguments and calls _param_memo. If the function is already a Command, the option is appended to its params; otherwise it is stored in a __click_params__ list on the function, which is picked up when the command is created.")
q("click", "callers", "Which functions call make_str, and what do they use it for?",
  [gold("click", C, "cmd_name = make_str(args[0])"),
   gold("click", U, "def make_str(", "return str(value)")],
  "Only Group.resolve_command in core.py calls it, to turn the first remaining argument (args[0]) into a command name string. make_str decodes bytes using the filesystem encoding, falling back to UTF-8 with replacement characters, and calls str() on anything else.")
q("click", "callers", "Where in click's decorators is get_current_context used, and why?",
  [gold("click", D, "return f(get_current_context(), *args, **kwargs)"),
   gold("click", D, "return f(get_current_context().obj, *args, **kwargs)"),
   gold("click", D, "ctx = get_current_context()", after=find("click", D, "def make_pass_decorator(")),
   gold("click", D, "ctx = get_current_context()", after=find("click", D, "def pass_meta_key("))],
  "pass_context, pass_obj, make_pass_decorator and pass_meta_key all call get_current_context() inside the wrapper they return, to fetch the active Context (or its obj, an object of a given type, or a meta value) and pass it to the decorated function.")

# ---------------- markupsafe ----------------
M, N = "src/markupsafe/__init__.py", "src/markupsafe/_native.py"
q("markupsafe", "lookup", "Which characters does markupsafe escape, and what does it replace them with?",
  [gold("markupsafe", N, "def _escape_inner(", ".replace('\"', \"&#34;\")")],
  "& becomes &amp;, > becomes &gt;, < becomes &lt;, ' becomes &#39; and \" becomes &#34;. This is _escape_inner in _native.py; a C version from _speedups is used instead when it's available.")
q("markupsafe", "lookup", "What does escape() do with an object that has an __html__ method?",
  [gold("markupsafe", M, 'if hasattr(s, "__html__"):', "return Markup(s.__html__())", after=find("markupsafe", M, "def escape(s"))],
  "It calls the object's __html__() and wraps the result in Markup without escaping it, trusting that it is already safe HTML.")
q("markupsafe", "lookup", "What is the difference between escape and escape_silent?",
  [gold("markupsafe", M, "if s is None:", "return escape(s)", after=find("markupsafe", M, "def escape_silent("))],
  "escape_silent treats None as an empty string and returns an empty Markup, while escape(None) returns Markup('None'). For any other value escape_silent just calls escape.")
q("markupsafe", "lookup", "Why use soft_str instead of str() on a Markup value?",
  [gold("markupsafe", M, "if not isinstance(s, str):", "=return s", after=find("markupsafe", M, "def soft_str("))],
  "soft_str only calls str() on values that aren't already strings, so a Markup object is returned unchanged and stays marked as safe. str() would turn it into a plain string, which would then be escaped a second time.")
q("markupsafe", "lookup", "What happens when you add a plain string to a Markup object?",
  [gold("markupsafe", M, "def __add__(self", "return NotImplemented"),
   gold("markupsafe", M, "def __radd__(self", "return NotImplemented")],
  "The plain string is escaped with self.escape before being joined, in either order (__add__ and __radd__), and the result is a Markup. Values that are neither strings nor have __html__ return NotImplemented.")
q("markupsafe", "multi", "How does the % formatting operator on Markup keep its arguments safe?",
  [gold("markupsafe", M, "def __mod__(self", "return self.__class__(super().__mod__(value))"),
   gold("markupsafe", M, "def __str__(self, /) -> str:", "return str(self.escape(self.obj))", after=find("markupsafe", M, "class _MarkupEscapeHelper"))],
  "__mod__ wraps every argument (each tuple item, a whole mapping, or a single value) in _MarkupEscapeHelper. When the string formatting converts the helper to text, its __str__ (and __repr__) escapes the wrapped object, so every inserted value is escaped.")
q("markupsafe", "lookup", "How does Markup.striptags remove tags and comments?",
  [gold("markupsafe", M, 'while (start := value.find("<", pos)) != -1:', "return self.__class__(value).unescape()")],
  "It scans for '<', skips over '<!-- ... -->' comments and '<...>' tags (stopping at an unclosed one), keeps the text between them, collapses all whitespace to single spaces and finally unescapes the result.")
q("markupsafe", "multi", "How does Markup.format make sure the values it inserts are escaped?",
  [gold("markupsafe", M, "def format(self, *args", "return self.__class__(formatter.vformat(self, args, kwargs))"),
   gold("markupsafe", M, "def format_field(self, value", "return str(self.escape(rv))")],
  "format uses an EscapeFormatter. For each field, format_field uses the value's __html_format__ or __html__ if it has one (raising an error if a format spec is given with only __html__), otherwise normal formatting, and the result is passed through escape.")
q("markupsafe", "lookup", "What does Markup.join do to the items it joins?",
  [gold("markupsafe", M, "def join(self", "return self.__class__(super().join(map(self.escape, iterable)))")],
  "It escapes every item with self.escape before joining them, and returns the result as Markup.")
q("markupsafe", "callers", "Which methods in markupsafe call Markup's escape method (self.escape) on values?",
  [gold("markupsafe", M, "return self.__class__(super().__add__(self.escape(value)))"),
   gold("markupsafe", M, "return self.escape(value).__add__(self)"),
   gold("markupsafe", M, "return self.__class__(super().join(map(self.escape, iterable)))"),
   gold("markupsafe", M, "return self.__class__(super().replace(old, self.escape(new), count))"),
   gold("markupsafe", M, "return str(self.escape(rv))"),
   gold("markupsafe", M, "return str(self.escape(self.obj))")],
  "__add__, __radd__, join, replace, ljust, rjust and center call self.escape on their arguments; EscapeFormatter.format_field escapes each formatted field; _MarkupEscapeHelper's __str__ and __repr__ escape the wrapped object (used by __mod__).")

# ---------------- fastapi ----------------
R, E, X, K, H, CC = ("fastapi/routing.py", "fastapi/encoders.py", "fastapi/exception_handlers.py",
                     "fastapi/security/api_key.py", "fastapi/security/http.py", "fastapi/concurrency.py")
q("fastapi", "lookup", "How does FastAPI serialize an endpoint's return value when the route has a response_model?",
  [gold("fastapi", R, "if field:", "exclude_none=exclude_none,", after=find("fastapi", R, "async def serialize_response("), end_offset=1)],
  "serialize_response validates the returned content against the response field (in a threadpool if the endpoint isn't async), raises ResponseValidationError if there are errors, and then serializes the value with field.serialize or field.serialize_json, applying include, exclude, by_alias and the exclude_* options.")
q("fastapi", "lookup", "What does FastAPI's serialize_response do when no response_model is set?",
  [gold("fastapi", R, "return jsonable_encoder(response_content)")],
  "Without a response field it skips validation and just converts the content with jsonable_encoder.")
q("fastapi", "lookup", "How does FastAPI run a normal def endpoint differently from an async def endpoint?",
  [gold("fastapi", R, "if is_coroutine:", "_run_sync_endpoint, function=dependant.call, arguments=values", after=find("fastapi", R, "async def run_endpoint_function("), end_offset=1)],
  "In run_endpoint_function, an async endpoint is awaited directly. A normal def endpoint is run with run_in_threadpool, in a worker thread, so it doesn't block the event loop.")
q("fastapi", "lookup", "What response does FastAPI send when a request fails validation?",
  [gold("fastapi", X, "async def request_validation_exception_handler(", 'content={"detail": jsonable_encoder(exc.errors())},', end_offset=1)],
  "request_validation_exception_handler returns a JSONResponse with status code 422 and a body of {\"detail\": ...} holding the validation errors, converted with jsonable_encoder.")
q("fastapi", "lookup", "When does FastAPI's http_exception_handler send a response without a body?",
  [gold("fastapi", X, "async def http_exception_handler(", '{"detail": exc.detail}, status_code=exc.status_code, headers=headers', end_offset=1)],
  "When is_body_allowed_for_status_code is false for the exception's status code (for example 204 or 304), it returns a plain Response with just the status code and headers. Otherwise it returns JSON {\"detail\": exc.detail}.")
q("fastapi", "multi", "How does APIKeyHeader read and check the API key, and what happens if it's missing?",
  [gold("fastapi", K, "api_key = request.headers.get(self.model.name)", "return self.check_api_key(api_key)"),
   gold("fastapi", K, "def check_api_key(self", "return api_key")],
  "APIKeyHeader.__call__ reads the request header named in the scheme and passes it to check_api_key. If the key is missing and auto_error is on, it raises a 401 'Not authenticated' HTTPException with a WWW-Authenticate: APIKey header; with auto_error off it returns None. Otherwise it returns the key.")
q("fastapi", "lookup", "How does FastAPI's HTTPBasic security scheme parse the Authorization header?",
  [gold("fastapi", H, 'authorization = request.headers.get("Authorization")', "return HTTPBasicCredentials(username=username, password=password)", after=find("fastapi", H, "class HTTPBasic("))],
  "It requires the scheme to be 'basic', base64-decodes the rest as ASCII and splits it at the first ':' into username and password. A wrong or missing scheme raises 401 (or returns None if auto_error is off); a decoding error or a missing ':' always raises the not-authenticated error.")
q("fastapi", "lookup", "Why does contextmanager_in_threadpool use its own CapacityLimiter for calling __exit__?",
  [gold("fastapi", CC, "# blocking __exit__ from running waiting on a free thread", "exit_limiter = CapacityLimiter(1)")],
  "So that __exit__ never has to wait for a free worker thread: if the context manager has its own pool (like a database connection pool), waiting could cause race conditions or deadlocks. A new limiter is created per call, so __exit__ effectively runs without a shared capacity limit.")
q("fastapi", "lookup", "How does jsonable_encoder handle Pydantic models and dataclasses?",
  [gold("fastapi", E, "if isinstance(obj, BaseModel):", "sqlalchemy_safe=sqlalchemy_safe,", after=find("fastapi", E, "def jsonable_encoder("), end_offset=1),
   gold("fastapi", E, "if dataclasses.is_dataclass(obj):", "sqlalchemy_safe=sqlalchemy_safe,", end_offset=1)],
  "A Pydantic model is turned into a dict with model_dump(mode='json', ...) using the include/exclude/alias options, and a dataclass with dataclasses.asdict. In both cases the resulting dict is passed back into jsonable_encoder recursively.")
q("fastapi", "callers", "Where is jsonable_encoder used outside encoders.py, and for what?",
  [gold("fastapi", X, 'content={"detail": jsonable_encoder(exc.errors())},'),
   gold("fastapi", R, "return jsonable_encoder(response_content)"),
   gold("fastapi", "fastapi/openapi/utils.py", "return jsonable_encoder(OpenAPI(**output), by_alias=True, exclude_none=True)"),
   gold("fastapi", "fastapi/openapi/docs.py", "jsonable_encoder(value)")],
  "Exception handlers use it to turn validation errors into JSON; serialize_response in routing.py uses it for return values when there is no response model (and routing.py also uses it for streamed/SSE data); openapi/utils.py uses it to encode security definitions, examples and the final OpenAPI schema; openapi/docs.py uses it for Swagger UI parameters and OAuth settings.")

out = Path(sys.argv[1])
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(Q, indent=2) + "\n")
from collections import Counter
print(f"wrote {len(Q)} questions to {out}")
print("per repo:", dict(Counter(x["repo"] for x in Q)))
print("per type:", dict(Counter(x["type"] for x in Q)))
