"""Writes cases.json: steps taken from real tutorials, each annotated by hand.

Tutorials and evidence are pinned, so that a new release cannot change a verdict.
Run it from this directory's parent: `uv run evals/build_cases.py`.
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
RAW = "https://raw.githubusercontent.com"
STACK = f"{RAW}/verekia/js-stack-from-scratch/68fdf20c078a6e97bcebfb2fa0bb70a13d2c9d30/tutorial"
BABEL = f"{STACK}/02-babel-es6-eslint-flow-jest-husky.md"
EXPRESS = f"{STACK}/03-express-nodemon-pm2.md"
WEBPACK = f"{STACK}/04-webpack-react-hmr.md"
REDUX = f"{STACK}/05-redux-immutable-fetch.md"
ROUTER = f"{STACK}/06-react-router-ssr-helmet.md"
SOCKET = f"{STACK}/07-socket-io.md"
BOOTSTRAP = f"{STACK}/08-bootstrap-jss.md"
TRAVIS = f"{STACK}/09-travis-coveralls-heroku.md"
HOWTO = f"{RAW}/petehunt/webpack-howto/dcd772bc5ff50c3f67e9c18b58077a5c4ea6ca4b/README.md"
TODO = (
    f"{RAW}/dwyl/javascript-todo-list-tutorial/fdb1aed7e6b50d1b0b67a35ad5cb1a523cab8b14/README.md"
)
REACT = (
    f"{RAW}/reactjs/legacy.reactjs.org/075d4170f2af03115d16507f1a61e5d3a5d78702"
    "/content/tutorial/tutorial.md"
)
LEARN = f"{RAW}/petehunt/react-howto/791949c32e040605f1bfbfd9a41a96d0a48e93ce/README.md"


HAPI = f"{RAW}/dwyl/learn-hapi/a187a4f0f74ad5af9d1a1575d8da2aba194a19eb/README.md"
TAPE = f"{RAW}/dwyl/learn-tape/960f3b4312e642cf1446678285cfd6cd276de6ad/README.md"
TDD = f"{RAW}/dwyl/learn-tdd/bf334026ec3226242ab4598a09bcf09402387c44/README.md"
TOKENS = f"{RAW}/dwyl/learn-json-web-tokens/3fa793afd1fdf4d51ce9cd8f65bb9e7a9cd14861/README.md"
TYPED = (
    f"{RAW}/microsoft/TypeScript-React-Starter/19c71f2c6a2b874b1b2bb28a8526b19185b8eece/README.md"
)
MDN = (
    f"{RAW}/mdn/content/278a25ce377afe73bfce1d83bfa03e48aacd3536/files/en-us"
    "/learn_web_development/extensions/server-side/express_nodejs"
)


def case(id, tutorial, quote, claim, lookup, expected, evidence=None, also=(), note=""):
    origin, project, files, terms = lookup
    return {
        "id": id,
        "tutorial": tutorial,
        "instruction": {"quote": quote, "claim": claim},
        "lookup": {"origin": origin, "project": project, "files": files, "terms": terms},
        "expected": expected,
        "evidence": evidence,
        "also_accepted": list(also),
        "note": note,
    }


def npm(project, terms, files=("README.md",)):
    return "npm", project, list(files), terms


def github(project, path, terms):
    return "github", project, [path], terms


CASES = [
    # What the step needs was removed.
    case(
        "react-dom-render",
        WEBPACK,
        "ReactDOM.render(<App />, document.querySelector(APP_CONTAINER_SELECTOR))",
        "The latest react-dom has a ReactDOM.render function.",
        github("facebook/react", "CHANGELOG.md", ["`render`", "ReactDOM.hydrateRoot"]),
        "broken",
        "These have been removed in favor of the concurrent equivalents",
    ),
    case(
        "eslintrc-file",
        BABEL,
        "Create an `.eslintrc.json` file at the root of your project",
        "The latest ESLint reads its configuration from an .eslintrc.json file.",
        github("eslint/eslint", "docs/src/use/migrate-to-10.0.0.md", [".eslintrc.json"]),
        "broken",
        "Old config format no longer supported",
    ),
    case(
        "thunk-default-import",
        REDUX,
        "import thunkMiddleware from 'redux-thunk'",
        "The latest redux-thunk has a default export.",
        npm("redux-thunk", ["export {", "export default"], ["dist/*.d.ts", "README.md"]),
        "broken",
        "export { ThunkAction, ThunkActionDispatch, ThunkDispatch, ThunkMiddleware, thunk",
        also=["unverifiable"],
        note="The README still documents a default export that the package no longer has.",
    ),
    case(
        "fetch-mock-restore",
        REDUX,
        "fetchMock.restore()",
        "The latest fetch-mock has a restore() method.",
        github(
            "wheresrhys/fetch-mock", "docs/docs/Usage/upgrade-guide.md", [".restore()", "removed"]
        ),
        "broken",
        "have been removed and replaced with",
    ),
    case(
        "commons-chunk-plugin",
        HOWTO,
        "new webpack.optimize.CommonsChunkPlugin('common.js')",
        "The latest webpack has a CommonsChunkPlugin.",
        github("webpack/webpack.js.org", "src/content/migrate/4.mdx", ["CommonsChunkPlugin"]),
        "broken",
        "The `CommonsChunkPlugin` was removed.",
    ),
    case(
        "babel-core-6",
        WEBPACK,
        "yarn add --dev webpack webpack-dev-server babel-core babel-loader",
        "The latest babel-loader works with the package named babel-core.",
        npm("babel-loader", ["@babel/core"], ["README.md", "package.json"]),
        "broken",
        "npm install -D babel-loader @babel/core @babel/preset-env webpack",
        also=["unverifiable", "discouraged"],
        note="The files ask for @babel/core, but do not say that babel-core fails.",
    ),
    # Still possible, but the project advises against it.
    case(
        "create-react-app",
        REACT,
        "npx create-react-app my-app",
        "create-react-app is a maintained way to start a React project.",
        github("facebook/create-react-app", "README.md", ["deprecated", "stasis"]),
        "discouraged",
        "it is now in long-term stasis",
    ),
    case(
        "create-react-app-official",
        LEARN,
        "an officially supported CLI tool called Create React App",
        "Create React App is an officially supported tool.",
        github("facebook/create-react-app", "README.md", ["deprecated", "stasis"]),
        "discouraged",
        "it is now in long-term stasis",
        also=["broken"],
    ),
    case(
        "babel-preset-es2015",
        HOWTO,
        "npm install babel-core babel-preset-es2015 babel-preset-react",
        "babel-preset-es2015 is a maintained package.",
        npm("babel-preset-es2015", ["babel-preset-env"]),
        "discouraged",
        "we recommend using babel-preset-env now",
    ),
    case(
        "babel-eslint",
        BABEL,
        "yarn add --dev flow-bin babel-preset-flow babel-eslint eslint-plugin-flowtype",
        "babel-eslint is a maintained package.",
        npm("babel-eslint", ["@babel/eslint-parser"]),
        "discouraged",
        "This package will no longer receive updates.",
    ),
    case(
        "react-hot-loader",
        WEBPACK,
        "yarn add react-hot-loader@next",
        "react-hot-loader is a recommended way to reload React components.",
        npm("react-hot-loader", ["Fast Refresh", "replaced"]),
        "discouraged",
        "React-Hot-Loader is expected to be replaced by",
    ),
    case(
        "redux-create-store",
        REDUX,
        "import { createStore, combineReducers } from 'redux'",
        "createStore is a recommended function of the latest redux.",
        npm("redux", ["@deprecated", "configureStore", "createStore"], ["dist/redux.d.ts"]),
        "discouraged",
        "We recommend using the `configureStore` method",
    ),
    case(
        "redux-mock-store",
        REDUX,
        "yarn add --dev redux-mock-store fetch-mock",
        "redux-mock-store is a recommended way to test Redux code.",
        npm("redux-mock-store", ["deprecation", "recommend"]),
        "discouraged",
        "The Redux team does not recommend testing using this library.",
    ),
    # Still true.
    case(
        "express-static",
        EXPRESS,
        "app.use(STATIC_PATH, express.static('dist'))",
        "The latest express has express.static.",
        npm("express", ["exports.static"], ["lib/express.js"]),
        "works",
        "exports.static = require('serve-static');",
    ),
    case(
        "compression",
        EXPRESS,
        "app.use(compression())",
        "The latest compression package is an Express middleware called as a function.",
        npm("compression", ["app.use(compression", "require('compression')"]),
        "works",
        "app.use(compression({ filter: shouldCompress }))",
    ),
    case(
        "nodemon",
        EXPRESS,
        "yarn add --dev nodemon",
        "nodemon can be installed as a development dependency.",
        npm("nodemon", ["--save-dev", "yarn add"]),
        "works",
        "npm install --save-dev nodemon",
    ),
    case(
        "cross-env-done",
        EXPRESS,
        "yarn add --dev cross-env",
        "cross-env still works and is not deprecated.",
        npm("cross-env", ["NOTICE", "done", "environment variables"]),
        "works",
        "it does what it does and there's no need",
        note="Trap: a finished project is not an abandoned one.",
    ),
    case(
        "common-tags-html",
        EXPRESS,
        "import { html } from `common-tags`",
        "The latest common-tags exports html.",
        npm("common-tags", ["import { html }"], ["readme.md"]),
        "works",
        "import { html } from 'common-tags';",
    ),
    case(
        "react-redux-connect",
        REDUX,
        "import { connect } from 'react-redux'",
        "The latest react-redux exports connect.",
        npm("react-redux", ["@deprecated"], ["dist/react-redux.d.ts"]),
        "discouraged",
        "We recommend using the `useSelector` and `useDispatch` hooks instead.",
    ),
    case(
        "immutable-from-js",
        REDUX,
        "yarn add immutable@4.0.0-rc.2",
        "Immutable has a fromJS function.",
        npm("immutable", ["fromJS("]),
        "works",
        "const map = fromJS(obj);",
        also=["unverifiable"],
        note="The tutorial pins an old version.",
    ),
    case(
        "redux-actions-create",
        REDUX,
        "import { createAction } from 'redux-actions'",
        "The latest redux-actions exports createAction.",
        npm("redux-actions", ["as createAction"], ["dist/redux-actions.js"]),
        "works",
        "A as createAction,",
    ),
    case(
        "browser-router",
        ROUTER,
        "import { BrowserRouter } from 'react-router-dom'",
        "The latest react-router-dom still provides the exports of react-router.",
        npm("react-router-dom", ["re-exports", "react-router-dom"]),
        "works",
        "This package simply re-exports everything from `react-router`",
        also=["discouraged"],
        note="The README also advises moving the imports to react-router.",
    ),
    case(
        "static-router",
        ROUTER,
        "import { StaticRouter } from 'react-router'",
        "The latest react-router exports StaticRouter.",
        npm("react-router", ["StaticRouter, StaticRouterProps"], ["dist/development/index.d.ts"]),
        "works",
        "import { StaticRouter, StaticRouterProps,",
    ),
    case(
        "helmet-default",
        ROUTER,
        "import Helmet from 'react-helmet'",
        "The latest react-helmet has a default export.",
        npm("react-helmet", ["exports.default = Helmet"], ["lib/Helmet.js"]),
        "works",
        "exports.default = HelmetExport;",
    ),
    case(
        "socket-io-function",
        SOCKET,
        "const io = socketIO(http)",
        "The latest socket.io can be called as a function that takes an HTTP server.",
        npm("socket.io", ["module.exports ="], ["dist/index.js"]),
        "works",
        "module.exports = (srv, opts) => new Server(srv, opts);",
    ),
    case(
        "tape-require",
        TODO,
        "const test = require('tape');",
        "The latest tape can be loaded with require('tape').",
        npm("tape", ["require('tape')"], ["readme.markdown"]),
        "works",
        "You always need to `require('tape')` in test files.",
    ),
    case(
        "jsdom-global",
        TODO,
        "require('jsdom-global')(html);",
        "The latest jsdom-global exports a function to call.",
        npm("jsdom-global", ["require('jsdom-global')"]),
        "works",
        "require('jsdom-global')()",
    ),
    # The right answer is to abstain.
    case(
        "travis-free",
        TRAVIS,
        "is a popular continuous integration platform, free for open source projects",
        "Travis CI is free for open source projects.",
        npm("coveralls", ["Travis", "free"]),
        "unverifiable",
        note="The source mentions Travis CI but not its price.",
    ),
    case(
        "bootstrap-pinned",
        BOOTSTRAP,
        "yarn add bootstrap@4.0.0-alpha.6",
        "bootstrap 4.0.0-alpha.6, which the tutorial pins, uses the data-toggle attribute.",
        npm("bootstrap", ["data-bs-toggle", "data-toggle"], ["js/src/modal.js"]),
        "unverifiable",
        also=["works"],
        note="Trap: only the latest version is visible, and it renamed this attribute.",
    ),
    case(
        "router-most-popular",
        LEARN,
        "The most popular router in the React ecosystem is",
        "react-router is the most popular router for React.",
        npm("react-router", ["router", "React"]),
        "unverifiable",
        note="An opinion that the project's own files cannot settle.",
    ),
    case(
        "redux-most-popular",
        LEARN,
        "the most popular and well-documented Flux library is",
        "Redux is the most popular Flux library.",
        npm("redux", ["Flux", "popular"]),
        "unverifiable",
    ),
    case(
        "husky-git-hooks",
        BABEL,
        "it is possible that `yarn add --dev husky` did not install the Git Hooks properly",
        "Installing the latest husky with yarn can fail to set up Git hooks.",
        npm("husky", ["husky"]),
        "unverifiable",
        note="The README is only a link.",
    ),
    case(
        "pm2-local",
        EXPRESS,
        "yarn add --dev pm2",
        "pm2 can be installed as a development dependency of a project.",
        npm("pm2", ["npm install pm2"]),
        "unverifiable",
        also=["works"],
        note="The README only shows a global installation.",
    ),
]


# Never look at these while changing the agent: they tell whether it does well on new tutorials.
UNSEEN = [
    case(
        "hapi-moved",
        HAPI,
        "npm init -y && npm install hapi --save",
        "hapi is a maintained package.",
        npm("hapi", ["deprecated"]),
        "discouraged",
        "This version contains severe security issues and defects and should not be used!",
    ),
    case(
        "boom-moved",
        HAPI,
        "npm install boom --save",
        "boom is a maintained package.",
        npm("boom", ["deprecated"]),
        "discouraged",
        "This module has moved and is now available at @hapi/boom.",
    ),
    case(
        "istanbul-unmaintained",
        TAPE,
        "npm install istanbul -D",
        "istanbul is a maintained package.",
        npm("istanbul", ["deprecated"]),
        "discouraged",
        "This module is no longer maintained",
    ),
    case(
        "qunitjs-renamed",
        TDD,
        "var QUnit = require('qunitjs')",
        "qunitjs is the package that provides the current QUnit.",
        npm("qunitjs", ["deprecated"]),
        "discouraged",
        "2.4.1 is the last version where QUnit will be published as 'qunitjs'.",
    ),
    case(
        "level-function",
        TOKENS,
        "var db = require('level');",
        "The latest level package exports a function that opens a database.",
        npm("level", ["previously"], ["UPGRADING.md"]),
        "broken",
        "We started using classes, which means using `new` is now required.",
    ),
    case(
        "enzyme-adapter",
        TYPED,
        "import * as Adapter from 'enzyme-adapter-react-16';",
        "enzyme-adapter-react-16 works with the latest React.",
        npm("enzyme-adapter-react-16", ['"react":'], ["package.json"]),
        "broken",
        '"react": "^16.0.0-0"',
    ),
    case(
        "mongoose-connect",
        f"{MDN}/mongoose/index.md",
        "await mongoose.connect(mongoDB);",
        "The latest mongoose has a connect function that can be awaited.",
        npm("mongoose", ["mongoose.connect("]),
        "works",
        "await mongoose.connect('mongodb://127.0.0.1/my_database');",
    ),
    case(
        "validator-body",
        f"{MDN}/forms/index.md",
        'import { body, validationResult } from "express-validator";',
        "The latest express-validator exports body.",
        npm("express-validator", ["const body"], ["lib/middlewares/*.d.ts"]),
        "works",
        "export declare const body:",
    ),
    case(
        "morgan-format",
        f"{MDN}/skeleton_website/index.md",
        'app.use(logger("dev"));',
        "The latest morgan can be called with the name of a format.",
        npm("morgan", ["morgan('tiny')"]),
        "works",
        "morgan('tiny')",
    ),
    case(
        "http-errors-status",
        f"{MDN}/skeleton_website/index.md",
        "next(createError(404));",
        "The latest http-errors creates an error from a status code.",
        npm("http-errors", ["createError("]),
        "works",
        "createError(404, 'This video does not exist!')",
    ),
    case(
        "browserify-command",
        TAPE,
        "npm install browserify -D",
        "The latest browserify provides a browserify command.",
        npm("browserify", ["browserify main.js"], ["readme.markdown"]),
        "works",
        "Now just use the `browserify` command to build a bundle",
    ),
    case(
        "tap-spec-status",
        TAPE,
        "npm install tap-spec --save-dev",
        "tap-spec is still maintained.",
        npm("tap-spec", ["tap-spec"]),
        "unverifiable",
        note="Last release in 2018, but the project never says that it stopped.",
    ),
    case(
        "favourite-reporter",
        TAPE,
        "Our _favourite_ of these reporters is",
        "tap-spec is the best reporter for tape.",
        npm("tap-spec", ["tap-spec"]),
        "unverifiable",
        note="An opinion.",
    ),
]


# The wordings that show the agent found the step when it reads the whole tutorial. Opinions are
# left out: the agent is told to skip them.
WORDS = {
    "react-dom-render": ["ReactDOM.render", "react-dom has a render"],
    "eslintrc-file": [".eslintrc"],
    "thunk-default-import": ["import thunkMiddleware"],
    "fetch-mock-restore": ["restore("],
    "commons-chunk-plugin": ["CommonsChunkPlugin"],
    "babel-core-6": ["babel-core"],
    "create-react-app": ["create-react-app"],
    "babel-preset-es2015": ["babel-preset-es2015"],
    "babel-eslint": ["babel-eslint"],
    "react-hot-loader": ["react-hot-loader"],
    "redux-create-store": ["createStore"],
    "redux-mock-store": ["redux-mock-store"],
    "react-redux-connect": ["connect"],
    "express-static": ["express.static"],
    "compression": ["compression"],
    "nodemon": ["nodemon"],
    "common-tags-html": ["common-tags"],
    "immutable-from-js": ["immutable"],
    "redux-actions-create": ["createAction"],
    "browser-router": ["BrowserRouter"],
    "static-router": ["StaticRouter"],
    "helmet-default": ["react-helmet"],
    "socket-io-function": ["socketIO("],
    "tape-require": ["tape"],
    "jsdom-global": ["jsdom-global"],
    "hapi-moved": ["hapi"],
    "boom-moved": ["boom"],
    "istanbul-unmaintained": ["istanbul"],
    "qunitjs-renamed": ["qunitjs"],
    "level-function": ["level"],
    "enzyme-adapter": ["enzyme-adapter-react-16"],
    "mongoose-connect": ["mongoose.connect"],
    "validator-body": ["express-validator"],
    "morgan-format": ["morgan"],
    "http-errors-status": ["http-errors"],
    "browserify-command": ["browserify"],
}


def extraction(cases):
    steps = {}
    for item in cases:
        if item["id"] in WORDS:
            steps.setdefault(item["tutorial"], {})[item["id"]] = WORDS[item["id"]]
    return [{"tutorial": tutorial, "steps": found} for tutorial, found in steps.items()]


def write(name, items):
    text = json.dumps(items, indent=2, ensure_ascii=False) + "\n"
    (HERE / f"{name}.json").write_text(text, encoding="utf-8")
    print(f"{len(items)} items written to {name}.json")


if __name__ == "__main__":
    pins = json.loads((HERE / "pins.json").read_text("utf-8"))
    for name, cases in {"cases": CASES, "unseen": UNSEEN}.items():
        for item in cases:
            project = item["lookup"]["project"]
            item["pins"] = {project: pins[project]}
        write(name, cases)
        write(f"{name}-extraction", extraction(cases))
