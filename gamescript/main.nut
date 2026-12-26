/**
 * OpenTTD Metrics GameScript
 *
 * Collects per-company and per-industry metrics every N ticks and
 * broadcasts them as JSON via GSAdmin.Send() to any connected
 * Admin Port client (e.g. the included Python bridge).
 *
 * Message types produced:
 *   "company"  – financial + fleet summary per company
 *   "industry" – production/transport stats per industry-cargo pair
 */
class MetricsGS extends GSController {

    // ------------------------------------------------------------------ //
    // Entry point
    // ------------------------------------------------------------------ //

    function Start() {
        GSLog.Info("[Metrics] GameScript started");

        local interval = GSGameScript.GetSetting("collection_interval");
        if (interval == null || interval <= 0) interval = 74;

        // Short initial delay so the map is fully loaded before we poll.
        this.Sleep(10);

        while (true) {
            this._Collect();
            this.Sleep(interval);
        }
    }

    // ------------------------------------------------------------------ //
    // Top-level collection
    // ------------------------------------------------------------------ //

    function _Collect() {
        local date  = GSDate.GetCurrentDate();
        local year  = GSDate.GetYear(date);
        local month = GSDate.GetMonth(date);

        local fleet = this._AggregateFleet();
        this._SendCompanies(year, month, fleet);
        this._SendIndustries(year, month);
    }

    // ------------------------------------------------------------------ //
    // Fleet aggregation (deity mode sees all vehicles)
    // ------------------------------------------------------------------ //

    function _AggregateFleet() {
        // Tables keyed by company ID (integer).
        local trains   = {};
        local rvs      = {};
        local ships    = {};
        local aircraft = {};
        local profit   = {};

        local vlist = GSVehicleList();
        for (local v = vlist.Begin(); !vlist.IsEnd(); v = vlist.Next()) {
            if (!GSVehicle.IsValidVehicle(v)) continue;

            local owner = GSVehicle.GetOwner(v);
            local vtype = GSVehicle.GetVehicleType(v);

            if (!(owner in trains)) {
                trains[owner]   <- 0;
                rvs[owner]      <- 0;
                ships[owner]    <- 0;
                aircraft[owner] <- 0;
                profit[owner]   <- 0;
            }

            if (vtype == GSVehicle.VT_RAIL)  { trains[owner]   <- trains[owner]   + 1; }
            if (vtype == GSVehicle.VT_ROAD)  { rvs[owner]      <- rvs[owner]      + 1; }
            if (vtype == GSVehicle.VT_WATER) { ships[owner]    <- ships[owner]    + 1; }
            if (vtype == GSVehicle.VT_AIR)   { aircraft[owner] <- aircraft[owner] + 1; }

            profit[owner] <- profit[owner] + GSVehicle.GetProfitLastYear(v);
        }

        return { trains = trains, rvs = rvs, ships = ships, aircraft = aircraft, profit = profit };
    }

    // ------------------------------------------------------------------ //
    // Per-company metrics
    // ------------------------------------------------------------------ //

    function _SendCompanies(year, month, fleet) {
        local clist = GSCompanyList();
        for (local c = clist.Begin(); !clist.IsEnd(); c = clist.Next()) {
            local payload = {
                type    = "company",
                id      = c,
                name    = GSCompany.GetName(c),
                year    = year,
                month   = month,

                // Financial
                balance  = GSCompany.GetBankBalance(c),
                income   = GSCompany.GetQuarterlyIncome(c, 0),
                expenses = GSCompany.GetQuarterlyExpenses(c, 0),

                // Performance
                cargo_delivered = GSCompany.GetQuarterlyCargoDelivered(c, 0),
                performance     = GSCompany.GetQuarterlyPerformanceRating(c, 0),
                company_value   = GSCompany.GetQuarterlyCompanyValue(c, 0),

                // Fleet counts
                trains   = (c in fleet.trains)   ? fleet.trains[c]   : 0,
                rvs      = (c in fleet.rvs)      ? fleet.rvs[c]      : 0,
                ships    = (c in fleet.ships)    ? fleet.ships[c]    : 0,
                aircraft = (c in fleet.aircraft) ? fleet.aircraft[c] : 0,

                // Profitability (previous economy-year)
                profit_last_year = (c in fleet.profit) ? fleet.profit[c] : 0,
            };

            if (!GSAdmin.Send(payload)) {
                GSLog.Warning("[Metrics] GSAdmin.Send failed for company " + c);
            }
        }
    }

    // ------------------------------------------------------------------ //
    // Per-industry metrics
    // ------------------------------------------------------------------ //

    function _SendIndustries(year, month) {
        local ilist = GSIndustryList();
        for (local i = ilist.Begin(); !ilist.IsEnd(); i = ilist.Next()) {
            local itype      = GSIndustry.GetIndustryType(i);
            local prod_cargos = GSIndustryType.GetProducedCargo(itype);

            for (local cargo = prod_cargos.Begin(); !prod_cargos.IsEnd(); cargo = prod_cargos.Next()) {
                local produced = GSIndustry.GetLastMonthProduction(i, cargo);
                if (produced <= 0) continue;

                local payload = {
                    type        = "industry",
                    id          = i,
                    cargo       = cargo,
                    year        = year,
                    month       = month,
                    produced    = produced,
                    transported = GSIndustry.GetLastMonthTransported(i, cargo),
                };

                if (!GSAdmin.Send(payload)) {
                    GSLog.Warning("[Metrics] GSAdmin.Send failed for industry " + i);
                }
            }
        }
    }
}
