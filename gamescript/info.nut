class MetricsGS extends GSInfo {
    function GetAuthor()      { return "OpenTTD Metrics"; }
    function GetName()        { return "OpenTTD Metrics"; }
    function GetShortName()   { return "OTTM"; }
    function GetDescription() { return "Collects game metrics and sends them to InfluxDB via the Admin Port"; }
    function GetVersion()     { return 1; }
    function GetAPIVersion()  { return "15"; }
    function GetDate()        { return "2024-01-01"; }
    function CreateInstance() { return "MetricsGS"; }
    function GetSettings() {
        AddSetting({
            name = "collection_interval",
            description = "Collection interval in ticks (74 ≈ 1 economy-month, 2200 ≈ 1 year)",
            min_value = 74,
            max_value = 22000,
            easy_value = 74,
            medium_value = 74,
            hard_value = 74,
            custom_value = 74,
            flags = 0
        });
    }
}

RegisterGS(MetricsGS());
