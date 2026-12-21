"""Industry starting points. Each entry defines a register, its workflow and typed fields."""
CATALOG = {
    "Real estate": [
        ("Properties", "Available|Reserved|Sold|Leased", "Address", "Property type", "Asking price:money"),
        ("Buyers", "Active|Shortlisted|Purchased", "Preferred area", "Budget:money"),
        ("Sellers", "Prospect|Listed|Closed", "Property", "Target price:money"),
        ("Site visits", "Scheduled|Completed|Cancelled", "Property", "Visit date:date", "Time:time"),
        ("Commissions", "Pending|Paid", "Agent", "Amount:money", "Due date:date")],
    "Healthcare": [
        ("Patients", "Registered|Active|Inactive", "Reference", "Registration date:date"),
        ("Practitioners", "Available|On leave", "Specialty", "Location"),
        ("Appointments", "Scheduled|Checked in|Completed|Cancelled", "Practitioner", "Appointment date:date", "Time:time")],
    "Education": [
        ("Students", "Enrolled|Graduated|Withdrawn", "Student ID", "Course", "Start date:date"),
        ("Teachers", "Active|On leave", "Subject", "Department"),
        ("Admissions", "Applied|Review|Admitted|Declined", "Program", "Application date:date"),
        ("Attendance", "Present|Absent|Excused", "Class", "Date:date"),
        ("Fees", "Due|Paid|Waived", "Term", "Amount:money", "Due date:date")],
    "Retail & e-commerce": [
        ("Products", "Listed|Draft|Archived", "SKU", "Unit price:money"),
        ("Inventory", "In stock|Low stock|Out of stock", "SKU", "Quantity:number", "Location"),
        ("Sales", "Pending|Paid|Returned", "Order ID", "Total:money", "Sale date:date"),
        ("Suppliers", "Active|Inactive", "Category", "Lead time in days:number")],
    "Construction": [
        ("Projects", "Active|Planning|On hold|Completed", "Site", "Budget:money", "Deadline:date"),
        ("Contractors", "Engaged|Shortlisted|Released", "Trade", "Rate:money"),
        ("Materials", "Ordered|Delivered|Used", "Quantity:number", "Supplier"),
        ("Expenses", "Pending|Approved|Paid", "Project", "Amount:money", "Date:date")],
    "Automotive": [
        ("Vehicles", "Available|Reserved|Sold", "Make and model", "Year:number", "Price:money"),
        ("Test drives", "Booked|Completed|Cancelled", "Vehicle", "Date:date", "Time:time"),
        ("Service jobs", "Booked|In progress|Completed", "Vehicle", "Service date:date", "Estimate:money")],
    "Software studio": [
        ("Projects", "Active|Planned|Delivered", "Repository", "Budget:money", "Deadline:date"),
        ("Developers", "Available|Assigned|On leave", "Skills", "Project"),
        ("Tickets", "Open|In progress|Resolved", "Priority", "Assignee", "Due date:date"),
        ("Subscriptions", "Active|Trial|Cancelled", "Plan", "Monthly fee:money", "Renewal:date")],
    "Travel & tourism": [
        ("Packages", "Available|Sold out|Retired", "Destination", "Price:money"),
        ("Bookings", "Reserved|Confirmed|Cancelled", "Package", "Departure:date", "Guests:number"),
        ("Itineraries", "Draft|Confirmed|Completed", "Destination", "Arrival:date", "Departure:date")],
    "Recruitment": [
        ("Candidates", "Active|Shortlisted|Placed|Rejected", "Position", "Experience in years:number"),
        ("Jobs", "Open|Filled|Closed", "Employer", "Openings:number", "Closing date:date"),
        ("Interviews", "Scheduled|Completed|Cancelled", "Interviewer", "Date:date", "Time:time"),
        ("Placements", "Offered|Accepted|Started", "Employer", "Start date:date", "Fee:money")],
    "Marketing agency": [
        ("Campaigns", "Planned|Live|Completed", "Channel", "Budget:money", "Launch date:date"),
        ("Deliverables", "In progress|Review|Approved", "Campaign", "Deadline:date"),
        ("Retainers", "Active|Paused|Ended", "Service", "Monthly fee:money", "Renewal:date")],
    "Consulting": [
        ("Engagements", "Active|Proposed|Completed", "Scope", "Fee:money", "Deadline:date"),
        ("Consultations", "Scheduled|Completed|Cancelled", "Topic", "Date:date", "Time:time"),
        ("Timesheets", "Draft|Approved|Billed", "Project", "Hours:number", "Date:date")],
    "Agriculture": [
        ("Crops", "Growing|Harvested|Sold", "Field", "Area:number", "Harvest date:date"),
        ("Equipment", "Available|In use|Maintenance", "Location", "Next service:date"),
        ("Deliveries", "Planned|Dispatched|Delivered", "Quantity:number", "Date:date")],
    "Energy & utilities": [
        ("Sites", "Active|Survey|Offline", "Address", "Capacity in kW:number"),
        ("Installations", "Scheduled|In progress|Completed", "Site", "Date:date", "Cost:money"),
        ("Inspections", "Due|Passed|Follow-up", "Inspector", "Date:date")],
    "Events": [
        ("Events", "Planned|Confirmed|Completed", "Venue", "Date:date", "Budget:money"),
        ("Venues", "Available|Reserved|Unavailable", "Address", "Capacity:number"),
        ("Vendors", "Shortlisted|Booked|Paid", "Service", "Fee:money")],
    "Financial services": [
        ("Applications", "Submitted|Review|Approved|Declined", "Product", "Submission date:date"),
        ("Portfolios", "Active|Closed", "Advisor", "Review date:date"),
        ("Reviews", "Scheduled|Completed", "Advisor", "Date:date")],
    "Fitness & wellness": [
        ("Memberships", "Active|Paused|Expired", "Plan", "Fee:money", "Renewal:date"),
        ("Classes", "Scheduled|Full|Completed", "Instructor", "Date:date", "Time:time"),
        ("Trainers", "Available|Booked", "Specialty", "Hourly rate:money")],
    "Food & beverage": [
        ("Reservations", "Booked|Seated|Cancelled", "Guests:number", "Date:date", "Time:time"),
        ("Orders", "Received|Preparing|Served", "Table", "Total:money"),
        ("Menu items", "Available|Unavailable", "Category", "Price:money")],
    "Hospitality": [
        ("Rooms", "Available|Occupied|Maintenance", "Room type", "Nightly rate:money"),
        ("Reservations", "Booked|Checked in|Checked out|Cancelled", "Room", "Arrival:date", "Departure:date"),
        ("Guest requests", "Open|Assigned|Resolved", "Room", "Request")],
    "Insurance": [
        ("Policies", "Active|Pending|Expired", "Coverage", "Premium:money", "Renewal:date"),
        ("Claims", "Submitted|Review|Settled", "Reference", "Amount:money", "Filed:date"),
        ("Assessments", "Pending|Completed", "Assessor", "Date:date")],
    "Legal services": [
        ("Matters", "Open|Pending|Closed", "Practice area", "Reference"),
        ("Hearings", "Scheduled|Adjourned|Completed", "Court", "Date:date", "Time:time"),
        ("Billable hours", "Unbilled|Billed", "Matter", "Hours:number", "Date:date")],
    "Logistics": [
        ("Shipments", "Booked|In transit|Delivered", "Tracking number", "Destination", "Expected delivery:date"),
        ("Fleet", "Available|Dispatched|Maintenance", "Registration", "Driver"),
        ("Routes", "Planned|Active|Completed", "Origin", "Destination", "Distance in km:number")],
    "Manufacturing": [
        ("Production orders", "Queued|In progress|Completed", "Product", "Units:number", "Due date:date"),
        ("Raw materials", "In stock|Low stock|Ordered", "Quantity:number", "Unit"),
        ("Suppliers", "Active|Inactive", "Material", "Lead time in days:number")],
    "Nonprofit": [
        ("Donations", "Pledged|Received|Cancelled", "Campaign", "Amount:money", "Date:date"),
        ("Volunteers", "Active|Inactive", "Skills", "Hours:number"),
        ("Programs", "Active|Planned|Completed", "Coordinator", "Budget:money")],
    "Professional services": [
        ("Projects", "Active|Planning|Completed", "Service", "Deadline:date", "Fee:money"),
        ("Appointments", "Booked|Completed|Cancelled", "Service", "Date:date", "Time:time"),
        ("Contracts", "Draft|Signed|Expired", "Value:money", "Expiry:date")],
    "Technology & SaaS": [
        ("Subscriptions", "Active|Trial|Cancelled", "Plan", "Monthly fee:money", "Renewal:date"),
        ("Demos", "Scheduled|Completed|Cancelled", "Presenter", "Date:date", "Time:time"),
        ("Tickets", "Open|In progress|Resolved", "Priority", "Assignee", "Due date:date")],
    "Wholesale": [
        ("Purchase orders", "Pending|Confirmed|Delivered", "Supplier", "Total:money", "Expected:date"),
        ("Stock", "Available|Low stock|Out of stock", "SKU", "Quantity:number"),
        ("Distributors", "Active|Inactive", "Territory", "Terms")],
    "Custom business": [
        ("Projects", "Planned|Active|Completed", "Category", "Budget:money", "Deadline:date"),
        ("Appointments", "Scheduled|Completed|Cancelled", "Location", "Date:date", "Time:time"),
        ("Orders", "Pending|Confirmed|Completed", "Reference", "Value:money", "Date:date")]
}
