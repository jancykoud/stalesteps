import pytest

from stalesteps.sources.exports import Unknown, called_names, imported_names, list_exports

PACKAGES = {
    "shop": (
        {
            "dist/index.d.ts": """
                export { Cart, type Item as CartItem } from './cart';
                export * from './tools.js';
                export * from 'shop-core';
                /* export { Ghost } */
                export declare function pay(): void;
                declare const secret: string;
            """,
            "dist/cart.d.ts": "export class Cart {}",
            "dist/tools.d.ts": "export const total: number; export default total;",
        },
        {"types": "./dist/index.d.ts"},
    ),
    "shop-core": ({"index.d.ts": "export interface Order {}"}, {}),
    "old": ({"index.d.ts": "declare function old(): void; export = old;"}, {}),
    "partial": ({"index.d.ts": "export * from './missing';"}, {}),
    "untyped": ({}, {}),
    "nested": (
        {"esm.d.mts": "export { x as default };"},
        {"exports": {".": {"import": {"types": "./esm.d.mts"}}}},
    ),
}


def test_the_list_follows_files_and_packages():
    exports = list_exports("shop", PACKAGES.get)
    assert exports.names == {"Cart", "CartItem", "total", "Order", "pay"}
    assert exports.path == "dist/index.d.ts"


def test_types_can_be_named_by_conditions():
    assert list_exports("nested", PACKAGES.get).names == {"default"}


@pytest.mark.parametrize("name", ["old", "partial", "untyped", "absent"])
def test_an_incomplete_list_is_refused(name):
    with pytest.raises(Unknown):
        list_exports(name, PACKAGES.get)


@pytest.mark.parametrize(
    ("quote", "names"),
    [
        ("import { Switch, Route as R } from 'shop'", ["Switch", "Route"]),
        ("import shop, { pay } from 'shop'", ["pay", "default"]),
        ("const { pay: buy } = require('shop')", ["pay"]),
        ("import * as shop from 'shop'", []),
        ("import type { Item } from 'shop'", ["Item"]),
        ("import { pay } from 'shop/extra'", []),
        ("import { pay } from 'other'", []),
    ],
)
def test_imported_names(quote, names):
    assert imported_names(quote, "shop") == names


def test_called_names_need_the_name_of_the_package():
    assert called_names("ReactDOM.render(<App />)", "react-dom") == ["render"]
    assert called_names("server.start()", "hapi") == []
