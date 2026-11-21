One fragment per spec that adds vendors, named `<spec>.toml`, each holding one `[<vendor>]` table per vendor.
`rudnik.vendors.load()` merges every `*.toml` here in file-name order into the vendor table; a vendor named twice is refused.
