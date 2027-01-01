import io
import unittest

import app as predifix
import pandas as pd
from reportlab.pdfgen import canvas


class PredifixAppTests(unittest.TestCase):
    def setUp(self):
        predifix.app.config["TESTING"] = True
        predifix.MACHINES[:] = [machine.copy() for machine in predifix.MACHINE_SEED]
        predifix.SETTINGS["downtime_cost_per_hour"] = 1500.0
        self.client = predifix.app.test_client()

    def test_dashboard_contains_explained_48_and_72_hour_risk(self):
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 200)
        machine = response.get_json()["machines"][0]
        self.assertIn("risk_48h", machine)
        self.assertIn("risk_72h", machine)
        self.assertEqual(machine["model"], "Random Forest")
        self.assertEqual(
            {factor["name"] for factor in machine["factors"]},
            {"Temperature", "Vibration", "Pressure", "Runtime"},
        )
        self.assertIn(machine["level"], {"Low", "Medium", "High"})

    def test_csv_import_updates_fleet_and_prediction(self):
        csv_data = (
            "machine_id,name,location,temperature,vibration,pressure,runtime_hours\n"
            "TEST-1,Test Mill,Line Z,88,8.2,6.1,9000\n"
        )
        response = self.client.post(
            "/api/import",
            data={"file": (io.BytesIO(csv_data.encode()), "telemetry.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["summary"]["fleet_size"], len(predifix.MACHINE_SEED) + 1)
        imported = next(machine for machine in response.get_json()["machines"] if machine["id"] == "TEST-1")
        self.assertEqual(imported["temperature"], 88)
        self.assertGreater(imported["risk_72h"], 0)

    def test_excel_and_pdf_imports(self):
        workbook = io.BytesIO()
        pd.DataFrame(
            [{
                "machine_id": "XLS-1",
                "temperature": 71,
                "vibration": 4,
                "pressure": 7,
                "runtime_hours": 6100,
            }]
        ).to_excel(workbook, index=False)
        workbook.seek(0)
        response = self.client.post(
            "/api/import",
            data={"file": (workbook, "telemetry.xlsx")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("XLS-1", [machine["id"] for machine in response.get_json()["machines"]])

        pdf = io.BytesIO()
        document = canvas.Canvas(pdf)
        text = document.beginText(40, 760)
        for line in (
            "Machine ID: PDF-1",
            "Temperature: 72",
            "Vibration: 4",
            "Pressure: 7",
            "Runtime Hours: 6200",
        ):
            text.textLine(line)
        document.drawText(text)
        document.save()
        pdf.seek(0)
        response = self.client.post(
            "/api/import",
            data={"file": (pdf, "maintenance.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("PDF-1", [machine["id"] for machine in response.get_json()["machines"]])

    def test_import_rejects_missing_telemetry(self):
        csv_data = "machine_id,temperature\nTEST-1,70\n"
        response = self.client.post(
            "/api/import",
            data={"file": (io.BytesIO(csv_data.encode()), "telemetry.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Invalid machine log", response.get_json()["error"])

    def test_telemetry_update_and_cost_configuration(self):
        response = self.client.post(
            "/api/telemetry",
            json={"id": "ROBOT-07", "temperature": 99},
        )
        self.assertEqual(response.status_code, 200)
        robot = next(machine for machine in response.get_json()["machines"] if machine["id"] == "ROBOT-07")
        self.assertEqual(robot["temperature"], 99)

        response = self.client.post("/api/settings", json={"downtime_cost_per_hour": 2000})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["summary"]["downtime_cost_per_hour"], 2000)
        self.assertEqual(self.client.post("/api/settings", json={"downtime_cost_per_hour": -1}).status_code, 400)

    def test_assistant_and_report_exports(self):
        response = self.client.post("/api/assistant", json={"message": "Explain CNC-204"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("72 hours", response.get_json()["answer"])
        self.assertEqual(self.client.get("/reports/pdf").mimetype, "application/pdf")
        self.assertEqual(
            self.client.get("/reports/excel").mimetype,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    def test_upload_validation(self):
        response = self.client.post(
            "/api/import",
            data={"file": (io.BytesIO(b"bad"), "telemetry.exe")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post("/api/assistant", json={"message": ""}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
